"""Core YOLO11s vehicle detection, tracking, counting, and H.264 annotation pipeline."""

from __future__ import annotations

import csv
import gc
import json
import os
import shutil
import subprocess
import threading
import time
import uuid
from collections import defaultdict
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import cv2


def _env_positive_int(var_name: str, default: int) -> int:
    raw = os.getenv(var_name, "").strip()
    if not raw:
        return default
    try:
        val = int(raw)
        return val if val > 0 else default
    except ValueError:
        return default


def _env_nonneg_int(var_name: str, default: int) -> int:
    raw = os.getenv(var_name, "").strip()
    if not raw:
        return default
    try:
        val = int(raw)
        return val if val >= 0 else default
    except ValueError:
        return default


DEFAULT_TORCH_THREADS = _env_positive_int("TORCH_NUM_THREADS", 2)
DEFAULT_YOLO_IMGSZ = _env_positive_int("YOLO_IMGSZ", 416)
DEFAULT_MAX_OUTPUT_WIDTH = _env_positive_int("MAX_OUTPUT_WIDTH", 768)
DEFAULT_MAX_DETECTION_FRAMES = _env_nonneg_int("MAX_DETECTION_FRAMES", 0)
DEFAULT_FFMPEG_PRESET = os.getenv("FFMPEG_PRESET", "ultrafast").strip() or "ultrafast"
DEFAULT_FFMPEG_THREADS = _env_positive_int("FFMPEG_THREADS", 1)
DEFAULT_FFMPEG_TIMEOUT_SECONDS = _env_positive_int("FFMPEG_TIMEOUT_SECONDS", 300)
DEFAULT_GC_INTERVAL = _env_positive_int("DETECTOR_GC_INTERVAL", 25)

# Cap BLAS/OpenMP worker pools before PyTorch loads to minimize CPU thread buffers.
os.environ.setdefault("OMP_NUM_THREADS", str(DEFAULT_TORCH_THREADS))
os.environ.setdefault("MKL_NUM_THREADS", str(DEFAULT_TORCH_THREADS))
os.environ.setdefault("OPENBLAS_NUM_THREADS", str(DEFAULT_TORCH_THREADS))

import torch  # noqa: E402

from .tracker import BaseTracker, CountingLine, Detection, IoUCentroidTracker, TrackedVehicle

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MODEL_PATH = Path(
    os.getenv("YOLO_MODEL_PATH", "").strip() or (PROJECT_ROOT / "models" / "best.pt")
)
DEFAULT_DETECTIONS_DIR = Path(
    os.getenv("DETECTIONS_DIR", "").strip() or (PROJECT_ROOT / "results" / "detections")
)
DEFAULT_YOLO_CONFIG_DIR = Path(
    os.getenv("YOLO_CONFIG_DIR", "").strip() or (PROJECT_ROOT / "results" / "ultralytics_config")
)

# Must be set before importing ultralytics to avoid AppData permission errors on Windows.
DEFAULT_YOLO_CONFIG_DIR.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("YOLO_CONFIG_DIR", str(DEFAULT_YOLO_CONFIG_DIR))

from ultralytics import YOLO  # noqa: E402

_MODEL_LOCK = threading.Lock()
_MODEL_CACHE: Dict[str, YOLO] = {}

# Distinct BGR palette for bounding boxes by class_id
_CLASS_PALETTE: List[Tuple[int, int, int]] = [
    (56, 178, 172),   # 0: Hatchback - teal
    (235, 134, 46),   # 1: Sedan - blue-orange
    (75, 192, 75),    # 2: SUV - green
    (204, 153, 51),   # 3: MUV - gold-blue
    (59, 89, 238),    # 4: Bus - red-orange
    (44, 44, 214),    # 5: Truck - red
    (214, 112, 218),  # 6: Three-wheeler - orchid
    (255, 191, 0),    # 7: Two-wheeler - deep sky blue
    (180, 105, 255),  # 8: LCV - pink
    (0, 165, 255),    # 9: Mini-bus - orange
    (147, 20, 255),   # 10: Tempo-traveller - deep pink
    (128, 255, 0),    # 11: Bicycle - chartreuse
    (255, 255, 0),    # 12: Van - cyan
]

ProgressCallback = Callable[[float, int, int, int], None]


def resolve_model_path(model_path: Optional[Path | str] = None) -> Path:
    """Resolve explicit model_path, YOLO_MODEL_PATH env var, or default models/best.pt."""
    if model_path:
        return Path(model_path).expanduser()
    env_path = os.getenv("YOLO_MODEL_PATH", "").strip()
    if env_path:
        return Path(env_path).expanduser()
    return DEFAULT_MODEL_PATH


def _configure_torch_cpu(num_threads: Optional[int] = None) -> None:
    """Apply conservative CPU thread limits without failing if PyTorch pools are locked."""
    threads = num_threads if (num_threads and num_threads > 0) else DEFAULT_TORCH_THREADS
    try:
        torch.set_num_threads(threads)
    except RuntimeError:
        pass
    try:
        torch.set_num_interop_threads(1)
    except RuntimeError:
        pass


def get_model(model_path: Optional[Path | str] = None) -> YOLO:
    """Load and cache the YOLO11s model thread-safely on CPU."""
    resolved = resolve_model_path(model_path)
    if not resolved.is_file():
        raise FileNotFoundError(f"YOLO model file not found: {resolved}")
    key = str(resolved.resolve())
    with _MODEL_LOCK:
        _configure_torch_cpu()
        if key not in _MODEL_CACHE:
            model = YOLO(key)
            _MODEL_CACHE[key] = model
        return _MODEL_CACHE[key]


def _resolve_ffmpeg() -> str:
    """Locate the FFmpeg binary from FFMPEG_BINARY, PATH, or standard Linux locations."""
    env_bin = os.getenv("FFMPEG_BINARY", "").strip()
    if env_bin:
        resolved = shutil.which(env_bin) or (env_bin if Path(env_bin).is_file() else None)
        if resolved:
            return str(resolved)
    found = shutil.which("ffmpeg")
    if found:
        return found
    for candidate in ("/usr/bin/ffmpeg", "/usr/local/bin/ffmpeg"):
        if Path(candidate).is_file():
            return candidate
    raise FileNotFoundError("ffmpeg executable not found on PATH.")


def _run_ffmpeg(
    cmd: List[str],
    output_path: Path,
    label: str,
    timeout_seconds: Optional[int] = None,
) -> Path:
    """Execute a bounded FFmpeg subprocess and remove partial output on timeout or error."""
    timeout_val = (
        timeout_seconds
        if (timeout_seconds is not None and timeout_seconds > 0)
        else _env_positive_int("FFMPEG_TIMEOUT_SECONDS", DEFAULT_FFMPEG_TIMEOUT_SECONDS)
    )
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=timeout_val,
        )
    except subprocess.TimeoutExpired as exc:
        output_path.unlink(missing_ok=True)
        raise RuntimeError(
            f"FFmpeg {label} timed out after {timeout_val}s."
        ) from exc

    if proc.returncode != 0 or not output_path.is_file():
        output_path.unlink(missing_ok=True)
        details = (proc.stdout or "")[-500:]
        raise RuntimeError(
            f"FFmpeg {label} failed (code {proc.returncode}): {details}"
        )
    return output_path


def transcode_to_h264(
    input_path: Path,
    output_path: Path,
    preset: Optional[str] = None,
    threads: Optional[int] = None,
    timeout_seconds: Optional[int] = None,
) -> Path:
    """Transcode a video to browser-compatible H.264 MP4 (yuv420p + faststart)."""
    ffmpeg_bin = _resolve_ffmpeg()
    ffmpeg_preset = (preset or os.getenv("FFMPEG_PRESET", DEFAULT_FFMPEG_PRESET)).strip() or "ultrafast"
    ffmpeg_threads = str(threads if (threads and threads > 0) else DEFAULT_FFMPEG_THREADS)
    cmd = [
        ffmpeg_bin,
        "-y",
        "-threads",
        ffmpeg_threads,
        "-i",
        str(input_path),
        "-c:v",
        "libx264",
        "-preset",
        ffmpeg_preset,
        "-crf",
        "23",
        "-threads",
        ffmpeg_threads,
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(output_path),
    ]
    return _run_ffmpeg(cmd, output_path, label="H.264 transcoding", timeout_seconds=timeout_seconds)


def _prescale_video_input(
    input_path: Path,
    output_path: Path,
    out_w: int,
    out_h: int,
    max_frames: int = 0,
    threads: Optional[int] = None,
    timeout_seconds: Optional[int] = None,
) -> Path:
    """Downscale an oversized source video to target dimensions in an isolated FFmpeg subprocess."""
    ffmpeg_bin = _resolve_ffmpeg()
    ffmpeg_threads = str(threads if (threads and threads > 0) else DEFAULT_FFMPEG_THREADS)
    cmd = [
        ffmpeg_bin,
        "-y",
        "-threads",
        ffmpeg_threads,
        "-i",
        str(input_path),
        "-vf",
        f"scale={out_w}:{out_h}",
        "-pix_fmt",
        "yuv420p",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-crf",
        "23",
        "-threads",
        ffmpeg_threads,
        "-an",
    ]
    if max_frames > 0:
        cmd.extend(["-frames:v", str(max_frames)])
    cmd.append(str(output_path))
    return _run_ffmpeg(cmd, output_path, label="pre-scale", timeout_seconds=timeout_seconds)


def _draw_annotations(
    frame,
    tracks: List[TrackedVehicle],
    scale_x: float,
    scale_y: float,
    unique_total: int,
    frame_idx: int,
    total_frames: int,
    counting_line: Optional[CountingLine] = None,
) -> None:
    """Draw tracked bounding boxes, IDs, class labels, and summary HUD onto frame in-place."""
    for track in tracks:
        x1, y1, x2, y2 = track.bbox
        sx1 = int(round(x1 * scale_x))
        sy1 = int(round(y1 * scale_y))
        sx2 = int(round(x2 * scale_x))
        sy2 = int(round(y2 * scale_y))

        color = _CLASS_PALETTE[track.class_id % len(_CLASS_PALETTE)]
        cv2.rectangle(frame, (sx1, sy1), (sx2, sy2), color, 2)

        label = f"#{track.track_id} {track.class_name} {track.confidence:.2f}"
        (tw, th), baseline = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        label_y = max(sy1 - 6, th + 6)
        cv2.rectangle(
            frame,
            (sx1, label_y - th - 6),
            (sx1 + tw + 6, label_y + baseline - 2),
            color,
            -1,
        )
        cv2.putText(
            frame,
            label,
            (sx1 + 3, label_y - 3),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )

    if counting_line is not None:
        h, w = frame.shape[:2]
        p1, p2 = counting_line.get_pixel_points((h, w))
        cv2.line(frame, p1, p2, (0, 255, 255), 2)

    # Top-left HUD banner
    hud_text = (
        f"Unique Vehicles: {unique_total}  |  In Frame: {len(tracks)}"
        f"  |  Frame: {frame_idx + 1}/{max(total_frames, 1)}"
    )
    (hw, hh), _ = cv2.getTextSize(hud_text, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
    cv2.rectangle(frame, (10, 10), (22 + hw, 24 + hh), (20, 24, 38), -1)
    cv2.putText(
        frame,
        hud_text,
        (16, 17 + hh),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.6,
        (255, 255, 255),
        2,
        cv2.LINE_AA,
    )


class VehicleDetector:
    """Runs YOLO11s detection, IoU+centroid tracking, unique counting, and video annotation."""

    def __init__(
        self,
        model_path: Optional[Path | str] = None,
        conf: float = 0.25,
        iou: float = 0.45,
        imgsz: Optional[int] = None,
        max_output_width: Optional[int] = None,
        device: str = "cpu",
        max_frames: Optional[int] = None,
    ) -> None:
        self.model_path = resolve_model_path(model_path)
        self.conf = conf
        self.iou = iou
        self.imgsz = (
            int(imgsz)
            if (imgsz is not None and imgsz > 0)
            else _env_positive_int("YOLO_IMGSZ", DEFAULT_YOLO_IMGSZ)
        )
        self.max_output_width = (
            int(max_output_width)
            if (max_output_width is not None and max_output_width > 0)
            else _env_positive_int("MAX_OUTPUT_WIDTH", DEFAULT_MAX_OUTPUT_WIDTH)
        )
        self.device = (device or "cpu").strip() or "cpu"
        self.max_frames = (
            int(max_frames)
            if (max_frames is not None and max_frames >= 0)
            else _env_nonneg_int("MAX_DETECTION_FRAMES", DEFAULT_MAX_DETECTION_FRAMES)
        )
        self.model = get_model(self.model_path)
        self.class_names: Dict[int, str] = {
            int(k): str(v) for k, v in self.model.names.items()
        }

    def process_video(
        self,
        video_path: Path | str,
        output_dir: Optional[Path | str] = None,
        job_id: Optional[str] = None,
        frame_stride: int = 2,
        conf: Optional[float] = None,
        iou: Optional[float] = None,
        tracker: Optional[BaseTracker] = None,
        counting_line: Optional[CountingLine] = None,
        progress_callback: Optional[ProgressCallback] = None,
    ) -> Dict[str, object]:
        """Detect, track, count, and annotate vehicles in a video file."""
        if frame_stride not in (1, 2, 3):
            raise ValueError(f"frame_stride must be 1, 2, or 3; got {frame_stride}")

        src_path = Path(video_path)
        if not src_path.is_file():
            raise FileNotFoundError(f"Input video not found: {src_path}")

        job_id = job_id or uuid.uuid4().hex[:12]
        out_dir = Path(output_dir) if output_dir else (DEFAULT_DETECTIONS_DIR / job_id)
        out_dir.mkdir(parents=True, exist_ok=True)

        conf_val = self.conf if conf is None else float(conf)
        iou_val = self.iou if iou is None else float(iou)

        active_tracker: BaseTracker = tracker or IoUCentroidTracker(
            class_names=self.class_names,
            iou_threshold=0.20,
            max_centroid_dist_ratio=0.10,
            max_age=max(6, 12 // frame_stride),
            min_hits=2 if frame_stride <= 2 else 1,
        )

        cap = cv2.VideoCapture(str(src_path))
        if not cap.isOpened():
            raise RuntimeError(f"Failed to open video with OpenCV: {src_path}")

        orig_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        orig_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
        if fps <= 0:
            fps = 30.0
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)

        # Compute output video dimensions (even pixels required by H.264 yuv420p)
        if self.max_output_width and orig_w > self.max_output_width:
            scale = self.max_output_width / float(orig_w)
            out_w = int(round(orig_w * scale))
            out_h = int(round(orig_h * scale))
        else:
            out_w, out_h = orig_w, orig_h

        out_w -= out_w % 2
        out_h -= out_h % 2
        out_w = max(out_w, 2)
        out_h = max(out_h, 2)
        scale_x = out_w / float(orig_w)
        scale_y = out_h / float(orig_h)

        max_frames_limit = self.max_frames
        prescaled_input_path = out_dir / "_prescaled_input.mp4"
        decode_is_prescaled = False
        box_rescale_needed = (out_w != orig_w or out_h != orig_h)

        # Fail closed when pre-scaling oversized videos so full-resolution 4K streams are never decoded in-process.
        if box_rescale_needed:
            cap.release()
            try:
                _prescale_video_input(
                    src_path,
                    prescaled_input_path,
                    out_w=out_w,
                    out_h=out_h,
                    max_frames=max_frames_limit,
                )
            except Exception as exc:
                prescaled_input_path.unlink(missing_ok=True)
                raise RuntimeError(
                    f"Pre-scaling oversized video '{src_path.name}' ({orig_w}x{orig_h} -> {out_w}x{out_h}) failed: {exc}"
                ) from exc

            cap = cv2.VideoCapture(str(prescaled_input_path))
            if not cap.isOpened():
                cap.release()
                prescaled_input_path.unlink(missing_ok=True)
                raise RuntimeError(
                    f"Failed to open pre-scaled video with OpenCV: {prescaled_input_path}"
                )
            decode_is_prescaled = True
            gc.collect()

        raw_video_path = out_dir / "_annotated_raw.mp4"
        final_video_path = out_dir / "annotated.mp4"
        counts_csv_path = out_dir / "counts.csv"
        summary_json_path = out_dir / "summary.json"

        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(str(raw_video_path), fourcc, fps, (out_w, out_h))
        if not writer.isOpened():
            cap.release()
            prescaled_input_path.unlink(missing_ok=True)
            raise RuntimeError(f"Failed to create VideoWriter at {raw_video_path}")

        start_time = time.perf_counter()
        frame_idx = 0
        processed_frames = 0
        latest_tracks: List[TrackedVehicle] = []
        latest_unique_total = 0
        frame_count_sum = 0
        peak_frame_count = 0
        peak_frame_index = 0
        frames_with_vehicles = 0

        effective_total_frames = (
            min(total_frames, max_frames_limit)
            if (max_frames_limit > 0 and total_frames > 0)
            else (max_frames_limit if max_frames_limit > 0 else total_frames)
        )
        resize_needed = box_rescale_needed and not decode_is_prescaled
        inv_scale_x = (orig_w / float(out_w)) if scale_x > 0 else 1.0
        inv_scale_y = (orig_h / float(out_h)) if scale_y > 0 else 1.0

        fieldnames = [
            "frame_index",
            "timestamp_s",
            "raw_detections",
            "frame_vehicle_count",
            "cumulative_unique_vehicles",
            "active_track_ids",
            "frame_class_breakdown",
        ]

        _configure_torch_cpu()

        try:
            try:
                with counts_csv_path.open("w", newline="", encoding="utf-8") as cf:
                    csv_writer = csv.DictWriter(cf, fieldnames=fieldnames)
                    csv_writer.writeheader()

                    while True:
                        if max_frames_limit > 0 and frame_idx >= max_frames_limit:
                            break

                        ret, frame = cap.read()
                        if not ret:
                            break

                        # Downscale oversized frames immediately if decoder pre-scale wasn't used.
                        if resize_needed:
                            work_frame = cv2.resize(frame, (out_w, out_h), interpolation=cv2.INTER_AREA)
                            del frame
                        else:
                            work_frame = frame

                        if frame_idx % frame_stride == 0:
                            with torch.inference_mode():
                                results = self.model.predict(
                                    source=work_frame,
                                    conf=conf_val,
                                    iou=iou_val,
                                    imgsz=self.imgsz,
                                    device=self.device,
                                    agnostic_nms=True,
                                    verbose=False,
                                )

                            detections: List[Detection] = []
                            for r in results:
                                if r.boxes is None:
                                    continue
                                boxes_xyxy = r.boxes.xyxy.cpu().numpy()
                                confs = r.boxes.conf.cpu().numpy()
                                clss = r.boxes.cls.cpu().numpy().astype(int)
                                for box, c, cls_id in zip(boxes_xyxy, confs, clss):
                                    if box_rescale_needed:
                                        x1 = float(box[0]) * inv_scale_x
                                        y1 = float(box[1]) * inv_scale_y
                                        x2 = float(box[2]) * inv_scale_x
                                        y2 = float(box[3]) * inv_scale_y
                                    else:
                                        x1 = float(box[0])
                                        y1 = float(box[1])
                                        x2 = float(box[2])
                                        y2 = float(box[3])
                                    detections.append(
                                        Detection(
                                            bbox=(x1, y1, x2, y2),
                                            confidence=float(c),
                                            class_id=int(cls_id),
                                            class_name=self.class_names.get(int(cls_id), str(cls_id)),
                                        )
                                    )
                                del boxes_xyxy, confs, clss
                            del results

                            latest_tracks = active_tracker.update(detections, (orig_h, orig_w))
                            if counting_line is not None:
                                counting_line.check_tracks(latest_tracks, (orig_h, orig_w))

                            unique_snapshot = active_tracker.get_unique_counts()
                            latest_unique_total = int(unique_snapshot["total_unique_vehicles"])

                            frame_vehicle_count = len(latest_tracks)
                            frame_count_sum += frame_vehicle_count
                            if frame_vehicle_count > 0:
                                frames_with_vehicles += 1
                            if frame_vehicle_count > peak_frame_count:
                                peak_frame_count = frame_vehicle_count
                                peak_frame_index = frame_idx

                            frame_class_counts: Dict[str, int] = defaultdict(int)
                            for tr in latest_tracks:
                                frame_class_counts[tr.class_name] += 1

                            csv_writer.writerow(
                                {
                                    "frame_index": frame_idx,
                                    "timestamp_s": round(frame_idx / fps, 3),
                                    "raw_detections": len(detections),
                                    "frame_vehicle_count": frame_vehicle_count,
                                    "cumulative_unique_vehicles": latest_unique_total,
                                    "active_track_ids": ";".join(str(tr.track_id) for tr in latest_tracks),
                                    "frame_class_breakdown": json.dumps(dict(frame_class_counts)),
                                }
                            )
                            processed_frames += 1
                            del detections, frame_class_counts

                            if progress_callback is not None:
                                denom = effective_total_frames if effective_total_frames > 0 else max(frame_idx + 1, 1)
                                pct = min(90.0, (frame_idx + 1) / denom * 90.0)
                                progress_callback(pct, frame_idx + 1, effective_total_frames, latest_unique_total)

                        _draw_annotations(
                            work_frame,
                            latest_tracks,
                            scale_x=scale_x,
                            scale_y=scale_y,
                            unique_total=latest_unique_total,
                            frame_idx=frame_idx,
                            total_frames=effective_total_frames or (frame_idx + 1),
                            counting_line=counting_line,
                        )
                        writer.write(work_frame)
                        del work_frame
                        frame_idx += 1

                        if frame_idx % DEFAULT_GC_INTERVAL == 0:
                            gc.collect()
            finally:
                cap.release()
                writer.release()
                prescaled_input_path.unlink(missing_ok=True)
                predictor = getattr(self.model, "predictor", None)
                if predictor is not None:
                    if hasattr(predictor, "results"):
                        predictor.results = None
                    if hasattr(predictor, "batch"):
                        predictor.batch = None
                gc.collect()

            if frame_idx == 0:
                raise RuntimeError(f"Video contained 0 readable frames: {src_path}")

            if progress_callback is not None:
                progress_callback(92.0, frame_idx, effective_total_frames or frame_idx, latest_unique_total)

            transcode_to_h264(raw_video_path, final_video_path)
        except Exception:
            counts_csv_path.unlink(missing_ok=True)
            final_video_path.unlink(missing_ok=True)
            raise
        finally:
            raw_video_path.unlink(missing_ok=True)

        elapsed_s = round(time.perf_counter() - start_time, 3)
        unique_final = active_tracker.get_unique_counts()
        unique_by_class: Dict[str, int] = dict(unique_final["unique_by_class"])

        all_classes_counts = {
            cls_name: unique_by_class.get(cls_name, 0)
            for _, cls_name in sorted(self.class_names.items())
        }

        avg_per_frame = (
            round(frame_count_sum / processed_frames, 2)
            if processed_frames > 0
            else 0.0
        )

        summary: Dict[str, object] = {
            "job_id": job_id,
            "source_video": src_path.name,
            "model_path": str(self.model_path.relative_to(PROJECT_ROOT))
            if self.model_path.is_relative_to(PROJECT_ROOT)
            else str(self.model_path),
            "model_classes": self.class_names,
            "settings": {
                "frame_stride": frame_stride,
                "conf": conf_val,
                "iou": iou_val,
                "imgsz": self.imgsz,
                "device": self.device,
                "max_output_width": self.max_output_width,
            },
            "video_info": {
                "original_resolution": f"{orig_w}x{orig_h}",
                "output_resolution": f"{out_w}x{out_h}",
                "fps": round(fps, 2),
                "total_frames": frame_idx,
                "processed_frames": processed_frames,
                "duration_s": round(frame_idx / fps, 2),
            },
            "counts": {
                "total_unique_vehicles": int(unique_final["total_unique_vehicles"]),
                "unique_by_class": unique_by_class,
                "all_classes_counts": all_classes_counts,
                "avg_vehicles_per_frame": avg_per_frame,
                "peak_vehicles_per_frame": peak_frame_count,
                "peak_frame_index": peak_frame_index,
                "frames_with_vehicles": frames_with_vehicles,
                "line_crossed_count": len(counting_line.crossed_ids) if counting_line else None,
            },
            "processing_time_s": elapsed_s,
            "outputs": {
                "annotated_video": str(final_video_path),
                "counts_csv": str(counts_csv_path),
                "summary_json": str(summary_json_path),
            },
        }

        summary_json_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

        if progress_callback is not None:
            progress_callback(100.0, frame_idx, frame_idx, int(unique_final["total_unique_vehicles"]))

        return summary


def process_video(
    video_path: Path | str,
    output_dir: Optional[Path | str] = None,
    job_id: Optional[str] = None,
    frame_stride: int = 2,
    conf: float = 0.25,
    iou: float = 0.45,
    imgsz: Optional[int] = None,
    max_output_width: Optional[int] = None,
    device: str = "cpu",
    max_frames: Optional[int] = None,
    progress_callback: Optional[ProgressCallback] = None,
) -> Dict[str, object]:
    """Convenience entry point using the cached YOLO11s models/best.pt detector."""
    detector = VehicleDetector(
        conf=conf,
        iou=iou,
        imgsz=imgsz,
        max_output_width=max_output_width,
        device=device,
        max_frames=max_frames,
    )
    return detector.process_video(
        video_path=video_path,
        output_dir=output_dir,
        job_id=job_id,
        frame_stride=frame_stride,
        progress_callback=progress_callback,
    )
