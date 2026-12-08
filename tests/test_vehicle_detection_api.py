"""Backend API tests for Phase 2 Vehicle Detection & Counting endpoints."""

from __future__ import annotations

import inspect
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
import torch
import yaml
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app import (  # noqa: E402
    _DETECTION_JOBS,
    _JOBS_LOCK,
    _run_detection_job,
    app,
    get_vehicle_detection_status,
    job_outputs_dir,
    sample_videos_dir,
)
from src.vehicle_detection.detector import (  # noqa: E402
    DEFAULT_FFMPEG_PRESET,
    DEFAULT_FFMPEG_TIMEOUT_SECONDS,
    DEFAULT_MAX_DETECTION_FRAMES,
    DEFAULT_MODEL_PATH,
    VehicleDetector,
    _run_ffmpeg,
    get_model,
    resolve_model_path,
    transcode_to_h264,
)


class VehicleDetectionAPITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app)
        cls.created_job_dirs: list[Path] = []
        cls.created_upload_files: list[Path] = []

    @classmethod
    def tearDownClass(cls) -> None:
        for job_dir in cls.created_job_dirs:
            if job_dir.exists():
                shutil.rmtree(job_dir, ignore_errors=True)
        for up_file in cls.created_upload_files:
            if up_file.exists():
                up_file.unlink(missing_ok=True)

    def test_existing_endpoints_preserved(self) -> None:
        health = self.client.get("/api/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json(), {"status": "ok"})

        samples = self.client.get("/api/sample-videos")
        self.assertEqual(samples.status_code, 200)
        filenames = {item["filename"] for item in samples.json().get("videos", [])}
        self.assertIn("rain.mp4", filenames)

        sample_stream = self.client.get("/api/sample-video/rain.mp4")
        self.assertEqual(sample_stream.status_code, 200)
        self.assertGreater(len(sample_stream.content), 1000)

        legacy_detections = self.client.get("/api/detections")
        self.assertEqual(legacy_detections.status_code, 200)
        self.assertIn("summary", legacy_detections.json())

    def test_run_validation_errors(self) -> None:
        # Invalid source_type
        r1 = self.client.post(
            "/api/vehicle-detection/run",
            json={"source_type": "url", "filename": "rain.mp4"},
        )
        self.assertEqual(r1.status_code, 422)

        # Invalid frame_stride
        r2 = self.client.post(
            "/api/vehicle-detection/run",
            json={"source_type": "sample", "filename": "rain.mp4", "frame_stride": 4},
        )
        self.assertEqual(r2.status_code, 422)

        # Invalid confidence
        r3 = self.client.post(
            "/api/vehicle-detection/run",
            json={"source_type": "sample", "filename": "rain.mp4", "confidence": 1.5},
        )
        self.assertEqual(r3.status_code, 422)

        # Path traversal / unknown sample filename
        r4 = self.client.post(
            "/api/vehicle-detection/run",
            json={"source_type": "sample", "filename": "../rain.mp4"},
        )
        self.assertEqual(r4.status_code, 400)

        r5 = self.client.post(
            "/api/vehicle-detection/run",
            json={"source_type": "sample", "filename": "unknown.mp4"},
        )
        self.assertEqual(r5.status_code, 400)

        # Missing uploaded file
        r6 = self.client.post(
            "/api/vehicle-detection/run",
            json={"source_type": "upload", "filename": "missing_video_xyz.mp4"},
        )
        self.assertEqual(r6.status_code, 404)

    def test_status_missing_and_invalid_and_failed_job(self) -> None:
        missing = self.client.get("/api/vehicle-detection/status/no_such_job_999")
        self.assertEqual(missing.status_code, 404)

        bad = self.client.get("/api/vehicle-detection/status/ab")
        self.assertEqual(bad.status_code, 400)

        # Simulate failed job handling
        fail_id = "test_fail_job"
        with _JOBS_LOCK:
            _DETECTION_JOBS[fail_id] = {
                "job_id": fail_id,
                "status": "queued",
                "progress": 0.0,
                "processed_frames": 0,
                "total_frames": 0,
                "unique_vehicles_so_far": 0,
                "error": None,
                "summary": None,
            }
        _run_detection_job(fail_id, Path("Z:/nonexistent_video_file.mp4"), 0.25, 2)
        self.created_job_dirs.append(job_outputs_dir / fail_id)

        resp = self.client.get(f"/api/vehicle-detection/status/{fail_id}")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["status"], "failed")
        self.assertTrue(body["error"])

    def test_status_disk_fallback_for_existing_output(self) -> None:
        resp = self.client.get("/api/vehicle-detection/status/test_rain")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["status"], "completed")
        self.assertEqual(body["progress"], 100.0)
        self.assertEqual(body["annotated_video_url"], "/detection_output/test_rain/annotated.mp4")

        vid_resp = self.client.get(body["annotated_video_url"])
        self.assertEqual(vid_resp.status_code, 200)
        self.assertGreater(len(vid_resp.content), 1000)

    def test_run_sample_rain_end_to_end(self) -> None:
        run_resp = self.client.post(
            "/api/vehicle-detection/run",
            json={"source_type": "sample", "filename": "rain.mp4"},
        )
        self.assertEqual(run_resp.status_code, 200)
        run_data = run_resp.json()
        job_id = run_data["job_id"]
        self.created_job_dirs.append(job_outputs_dir / job_id)
        self.assertEqual(run_data["frame_stride"], 2)
        self.assertEqual(run_data["status"], "queued")

        status_resp = self.client.get(f"/api/vehicle-detection/status/{job_id}")
        self.assertEqual(status_resp.status_code, 200)
        status_data = status_resp.json()
        self.assertEqual(status_data["status"], "completed")
        self.assertEqual(status_data["progress"], 100.0)
        self.assertIsNotNone(status_data["summary"])
        self.assertEqual(status_data["summary"]["counts"]["total_unique_vehicles"], 12)

        # Verify static outputs are downloadable through /detection_output
        for key in ("annotated_video_url", "counts_csv_url", "summary_json_url"):
            url = status_data[key]
            self.assertTrue(url.startswith(f"/detection_output/{job_id}/"))
            out_resp = self.client.get(url)
            self.assertEqual(out_resp.status_code, 200, f"Failed fetching {url}")
            self.assertGreater(len(out_resp.content), 100)

    def test_upload_and_run_detection_flow(self) -> None:
        # Build a tiny 6-frame synthetic MP4 video for fast upload -> detection verification
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_mp4 = Path(tmpdir) / "tiny_test.mp4"
            writer = cv2.VideoWriter(
                str(tmp_mp4),
                cv2.VideoWriter_fourcc(*"mp4v"),
                10.0,
                (320, 240),
            )
            for _ in range(6):
                writer.write(np.zeros((240, 320, 3), dtype=np.uint8))
            writer.release()

            with tmp_mp4.open("rb") as fh:
                up_resp = self.client.post(
                    "/api/upload-video",
                    files={"file": ("tiny_test.mp4", fh, "video/mp4")},
                )

        self.assertEqual(up_resp.status_code, 200)
        up_data = up_resp.json()
        self.assertTrue(up_data["success"])
        uploaded_name = up_data["filename"]
        self.created_upload_files.append(PROJECT_ROOT / "results" / "uploads" / uploaded_name)

        run_resp = self.client.post(
            "/api/vehicle-detection/run",
            json={
                "source_type": "upload",
                "filename": uploaded_name,
                "confidence": 0.3,
                "frame_stride": 3,
            },
        )
        self.assertEqual(run_resp.status_code, 200)
        job_id = run_resp.json()["job_id"]
        self.created_job_dirs.append(job_outputs_dir / job_id)

        status_resp = self.client.get(f"/api/vehicle-detection/status/{job_id}")
        self.assertEqual(status_resp.status_code, 200)
        status_data = status_resp.json()
        self.assertEqual(status_data["status"], "completed")
        self.assertEqual(status_data["summary"]["settings"]["frame_stride"], 3)
        self.assertEqual(status_data["summary"]["video_info"]["total_frames"], 6)

    def test_sample_videos_discovery_all_three(self) -> None:
        resp = self.client.get("/api/sample-videos")
        self.assertEqual(resp.status_code, 200)
        videos = resp.json().get("videos", [])
        by_filename = {item["filename"]: item for item in videos}
        self.assertEqual(set(by_filename.keys()), {"day.mp4", "night.mp4", "rain.mp4"})
        for fname in ("day.mp4", "night.mp4", "rain.mp4"):
            self.assertTrue((sample_videos_dir / fname).is_file())
            self.assertEqual(by_filename[fname]["url"], f"/api/sample-video/{fname}")

    def test_model_path_resolution_and_missing_error(self) -> None:
        self.assertTrue(DEFAULT_MODEL_PATH.is_file())
        self.assertEqual(DEFAULT_MODEL_PATH.name, "best.pt")

        with patch.dict(os.environ, {"YOLO_MODEL_PATH": "/custom/models/best.pt"}):
            self.assertEqual(resolve_model_path(), Path("/custom/models/best.pt"))
            with self.assertRaises(FileNotFoundError):
                get_model()

    def test_detector_cpu_inference_mode_and_configurable_limits(self) -> None:
        detector = VehicleDetector(imgsz=320, max_output_width=640, max_frames=4, device="cpu")
        observed_calls: list[dict[str, object]] = []
        orig_predict = detector.model.predict

        def spy_predict(*args, **kwargs):
            observed_calls.append(
                {
                    "device": kwargs.get("device"),
                    "imgsz": kwargs.get("imgsz"),
                    "inference_mode": torch.is_inference_mode_enabled(),
                    "source_shape": kwargs["source"].shape,
                }
            )
            return orig_predict(*args, **kwargs)

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            tmp_mp4 = tmp_path / "hd_test.mp4"
            writer = cv2.VideoWriter(
                str(tmp_mp4),
                cv2.VideoWriter_fourcc(*"mp4v"),
                10.0,
                (1280, 720),
            )
            for _ in range(8):
                writer.write(np.zeros((720, 1280, 3), dtype=np.uint8))
            writer.release()

            with patch.object(detector.model, "predict", side_effect=spy_predict):
                summary = detector.process_video(
                    tmp_mp4,
                    output_dir=tmp_path / "out",
                    job_id="test_mem_cfg",
                    frame_stride=2,
                )

            self.assertEqual(summary["settings"]["device"], "cpu")
            self.assertEqual(summary["settings"]["imgsz"], 320)
            self.assertEqual(summary["settings"]["max_output_width"], 640)
            self.assertEqual(summary["video_info"]["original_resolution"], "1280x720")
            self.assertEqual(summary["video_info"]["output_resolution"], "640x360")
            self.assertEqual(summary["video_info"]["total_frames"], 4)
            self.assertEqual(summary["video_info"]["processed_frames"], 2)
            self.assertTrue((tmp_path / "out" / "counts.csv").is_file())
            self.assertTrue((tmp_path / "out" / "annotated.mp4").is_file())

        self.assertEqual(len(observed_calls), 2)
        for call in observed_calls:
            self.assertEqual(call["device"], "cpu")
            self.assertEqual(call["imgsz"], 320)
            self.assertTrue(call["inference_mode"])
            self.assertEqual(call["source_shape"], (360, 640, 3))

    def test_concurrent_detection_limit_and_serialization(self) -> None:
        busy_id = "test_busy_job"
        with _JOBS_LOCK:
            _DETECTION_JOBS[busy_id] = {"job_id": busy_id, "status": "processing"}
        try:
            with patch.dict(os.environ, {"MAX_PENDING_DETECTION_JOBS": "1"}):
                resp = self.client.post(
                    "/api/vehicle-detection/run",
                    json={"source_type": "sample", "filename": "rain.mp4"},
                )
            self.assertEqual(resp.status_code, 429)
        finally:
            with _JOBS_LOCK:
                _DETECTION_JOBS.pop(busy_id, None)

        state = {"active": 0, "max_active": 0}
        state_lock = threading.Lock()

        def fake_process_video(**kwargs):
            with state_lock:
                state["active"] += 1
                state["max_active"] = max(state["max_active"], state["active"])
            try:
                time.sleep(0.05)
                return {
                    "job_id": kwargs["job_id"],
                    "source_video": "rain.mp4",
                    "counts": {"total_unique_vehicles": 0},
                    "video_info": {"total_frames": 1},
                }
            finally:
                with state_lock:
                    state["active"] -= 1

        j1, j2 = "serial_job_1", "serial_job_2"
        with _JOBS_LOCK:
            _DETECTION_JOBS[j1] = {"job_id": j1, "status": "queued"}
            _DETECTION_JOBS[j2] = {"job_id": j2, "status": "queued"}
        try:
            with patch("backend.app.process_video", side_effect=fake_process_video):
                t1 = threading.Thread(target=_run_detection_job, args=(j1, Path("rain.mp4"), 0.25, 2))
                t2 = threading.Thread(target=_run_detection_job, args=(j2, Path("rain.mp4"), 0.25, 2))
                t1.start()
                t2.start()
                t1.join(timeout=5)
                t2.join(timeout=5)
            self.assertEqual(state["max_active"], 1)
            with _JOBS_LOCK:
                self.assertEqual(_DETECTION_JOBS[j1]["status"], "completed")
                self.assertEqual(_DETECTION_JOBS[j2]["status"], "completed")
        finally:
            with _JOBS_LOCK:
                _DETECTION_JOBS.pop(j1, None)
                _DETECTION_JOBS.pop(j2, None)

    def test_prescale_failure_fails_closed_without_reopening_original(self) -> None:
        detector = VehicleDetector(imgsz=320, max_output_width=640, device="cpu")
        real_vc = cv2.VideoCapture
        opened_paths: list[str] = []

        def spy_vc(path_arg, *args, **kwargs):
            opened_paths.append(str(path_arg))
            return real_vc(path_arg, *args, **kwargs)

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            oversized_mp4 = tmp_path / "oversized_4k_mock.mp4"
            writer = cv2.VideoWriter(
                str(oversized_mp4),
                cv2.VideoWriter_fourcc(*"mp4v"),
                10.0,
                (1280, 720),
            )
            for _ in range(4):
                writer.write(np.zeros((720, 1280, 3), dtype=np.uint8))
            writer.release()

            out_dir = tmp_path / "out_fail"
            with (
                patch("src.vehicle_detection.detector.cv2.VideoCapture", side_effect=spy_vc),
                patch(
                    "src.vehicle_detection.detector._prescale_video_input",
                    side_effect=RuntimeError("simulated prescale failure"),
                ),
            ):
                with self.assertRaises(RuntimeError) as ctx:
                    detector.process_video(oversized_mp4, output_dir=out_dir, job_id="fail_prescale")

            self.assertIn("Pre-scaling oversized video", str(ctx.exception))
            self.assertEqual(opened_paths, [str(oversized_mp4)])
            self.assertFalse((out_dir / "_prescaled_input.mp4").exists())
            self.assertFalse((out_dir / "_annotated_raw.mp4").exists())
            self.assertFalse((out_dir / "counts.csv").exists())

            # Non-oversized video must bypass _prescale_video_input cleanly.
            small_mp4 = tmp_path / "small.mp4"
            writer_sm = cv2.VideoWriter(
                str(small_mp4),
                cv2.VideoWriter_fourcc(*"mp4v"),
                10.0,
                (320, 240),
            )
            for _ in range(4):
                writer_sm.write(np.zeros((240, 320, 3), dtype=np.uint8))
            writer_sm.release()

            with patch(
                "src.vehicle_detection.detector._prescale_video_input",
                side_effect=AssertionError("should not prescale small video"),
            ):
                sm_summary = detector.process_video(
                    small_mp4, output_dir=tmp_path / "out_small", job_id="ok_small"
                )
            self.assertEqual(sm_summary["video_info"]["total_frames"], 4)

    def test_ffmpeg_timeout_handling_and_cleanup(self) -> None:
        self.assertEqual(DEFAULT_FFMPEG_TIMEOUT_SECONDS, 300)

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            in_mp4 = tmp_path / "in.mp4"
            out_mp4 = tmp_path / "out.mp4"
            in_mp4.write_bytes(b"0")
            out_mp4.write_bytes(b"partial")

            with (
                patch.dict(os.environ, {"FFMPEG_TIMEOUT_SECONDS": "7"}),
                patch(
                    "src.vehicle_detection.detector.subprocess.run",
                    side_effect=subprocess.TimeoutExpired(cmd="ffmpeg", timeout=7),
                ) as mock_run,
            ):
                with self.assertRaises(RuntimeError) as ctx:
                    transcode_to_h264(in_mp4, out_mp4)
                self.assertIn("timed out after 7s", str(ctx.exception))
                self.assertEqual(mock_run.call_args.kwargs.get("timeout"), 7)
                self.assertFalse(out_mp4.exists())

            # Real subprocess timeout test verifying process termination & cleanup
            out_mp4.write_bytes(b"partial_real")
            with self.assertRaises(RuntimeError) as ctx_real:
                _run_ffmpeg(
                    [sys.executable, "-c", "import time; time.sleep(5)"],
                    out_mp4,
                    label="real timeout probe",
                    timeout_seconds=1,
                )
            self.assertIn("timed out after 1s", str(ctx_real.exception))
            self.assertFalse(out_mp4.exists())

    def test_failed_transcode_cleans_up_raw_and_incomplete_csv(self) -> None:
        detector = VehicleDetector(imgsz=320, max_output_width=640, device="cpu")
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            vid_mp4 = tmp_path / "tiny.mp4"
            writer = cv2.VideoWriter(
                str(vid_mp4),
                cv2.VideoWriter_fourcc(*"mp4v"),
                10.0,
                (320, 240),
            )
            for _ in range(4):
                writer.write(np.zeros((240, 320, 3), dtype=np.uint8))
            writer.release()

            out_dir = tmp_path / "out_transcode_fail"

            def failing_transcode(inp: Path, outp: Path, **kwargs):
                outp.write_bytes(b"corrupt_partial")
                raise RuntimeError("simulated h264 error")

            with patch("src.vehicle_detection.detector.transcode_to_h264", side_effect=failing_transcode):
                with self.assertRaises(RuntimeError) as ctx:
                    detector.process_video(vid_mp4, output_dir=out_dir, job_id="fail_h264")

            self.assertIn("simulated h264 error", str(ctx.exception))
            self.assertFalse((out_dir / "_annotated_raw.mp4").exists())
            self.assertFalse((out_dir / "counts.csv").exists())
            self.assertFalse((out_dir / "annotated.mp4").exists())

    def test_render_frame_limit_and_sample_videos_end_to_end(self) -> None:
        self.assertEqual(DEFAULT_MAX_DETECTION_FRAMES, 0)
        render_cfg = yaml.safe_load((PROJECT_ROOT / "render.yaml").read_text(encoding="utf-8"))
        backend_svc = next(s for s in render_cfg["services"] if s["name"] == "ai-traffic-backend")
        env_map = {item["key"]: item.get("value") for item in backend_svc["envVars"]}
        self.assertEqual(env_map.get("MAX_DETECTION_FRAMES"), "450")

        # Verify MAX_DETECTION_FRAMES caps both pre-scale and OpenCV processing cleanly
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            hd_mp4 = tmp_path / "hd8.mp4"
            writer = cv2.VideoWriter(
                str(hd_mp4),
                cv2.VideoWriter_fourcc(*"mp4v"),
                10.0,
                (1280, 720),
            )
            for _ in range(8):
                writer.write(np.zeros((720, 1280, 3), dtype=np.uint8))
            writer.release()

            with patch.dict(os.environ, {"MAX_DETECTION_FRAMES": "3", "MAX_OUTPUT_WIDTH": "640", "YOLO_IMGSZ": "320"}):
                detector = VehicleDetector(device="cpu")
                cap_summary = detector.process_video(
                    hd_mp4, output_dir=tmp_path / "out_cap", job_id="cap_3", frame_stride=2
                )
            self.assertEqual(cap_summary["video_info"]["total_frames"], 3)
            self.assertEqual(cap_summary["video_info"]["processed_frames"], 2)

        # Verify all three bundled sample videos run end-to-end completely under MAX_DETECTION_FRAMES=450
        # Note: night.mp4 reports CAP_PROP_FRAME_COUNT=352 in container metadata but contains 351 decodable frames.
        expected_frames = {"day.mp4": 149, "rain.mp4": 194, "night.mp4": 351}
        with patch.dict(
            os.environ,
            {
                "MAX_DETECTION_FRAMES": "450",
                "MAX_OUTPUT_WIDTH": "768",
                "YOLO_IMGSZ": "416",
            },
        ):
            for fname, exp_count in expected_frames.items():
                run_resp = self.client.post(
                    "/api/vehicle-detection/run",
                    json={"source_type": "sample", "filename": fname},
                )
                self.assertEqual(run_resp.status_code, 200, f"Failed queuing {fname}")
                job_id = run_resp.json()["job_id"]
                self.created_job_dirs.append(job_outputs_dir / job_id)
                status_data = self.client.get(f"/api/vehicle-detection/status/{job_id}").json()
                self.assertEqual(status_data["status"], "completed", f"Job failed for {fname}: {status_data}")
                self.assertEqual(status_data["summary"]["video_info"]["total_frames"], exp_count)
                self.assertTrue((job_outputs_dir / job_id / "annotated.mp4").is_file())
                self.assertTrue((job_outputs_dir / job_id / "counts.csv").is_file())

    def test_ultrafast_ffmpeg_preset_and_async_status_endpoint(self) -> None:
        self.assertEqual(DEFAULT_FFMPEG_PRESET, "ultrafast")
        self.assertTrue(inspect.iscoroutinefunction(get_vehicle_detection_status))

        render_cfg = yaml.safe_load((PROJECT_ROOT / "render.yaml").read_text(encoding="utf-8"))
        backend_svc = next(s for s in render_cfg["services"] if s["name"] == "ai-traffic-backend")
        env_map = {item["key"]: item.get("value") for item in backend_svc["envVars"]}
        self.assertEqual(env_map.get("FFMPEG_PRESET"), "ultrafast")

        with tempfile.TemporaryDirectory() as tmpdir:
            in_mp4 = Path(tmpdir) / "raw.mp4"
            out_mp4 = Path(tmpdir) / "annotated.mp4"
            in_mp4.write_bytes(b"0")
            captured_cmds: list[list[str]] = []

            def fake_run_ffmpeg(cmd, output_path, label, timeout_seconds=None):
                captured_cmds.append(list(cmd))
                return output_path

            with patch("src.vehicle_detection.detector._run_ffmpeg", side_effect=fake_run_ffmpeg):
                transcode_to_h264(in_mp4, out_mp4)

            self.assertEqual(len(captured_cmds), 1)
            cmd = captured_cmds[0]
            self.assertEqual(cmd[cmd.index("-preset") + 1], "ultrafast")
            self.assertEqual(cmd[cmd.index("-crf") + 1], "23")
            self.assertEqual(cmd[cmd.index("-pix_fmt") + 1], "yuv420p")
            self.assertEqual(cmd[cmd.index("-movflags") + 1], "+faststart")
            self.assertIn("-threads", cmd)


if __name__ == "__main__":
    unittest.main(verbosity=2)
