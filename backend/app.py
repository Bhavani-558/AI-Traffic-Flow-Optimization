
import csv
import gc
import json
import math
import os
import re
import sys
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Literal, Optional

from fastapi import BackgroundTasks, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

# Check for python-multipart (required for UploadFile handling)
try:
    import multipart  # noqa: F401
except ImportError:
    multipart = None

def _resolve_dir_env(var_name: str, default_path: Path) -> Path:
    raw = os.getenv(var_name, "").strip()
    return Path(raw).expanduser() if raw else default_path


def _env_positive_int(var_name: str, default: int) -> int:
    raw = os.getenv(var_name, "").strip()
    if not raw:
        return default
    try:
        val = int(raw)
        return val if val > 0 else default
    except ValueError:
        return default


def _parse_cors_origins() -> list[str]:
    default_origins = [
        "http://localhost:5173",
        "http://127.0.0.1:5174",
        "http://localhost:5174",
    ]
    raw = os.getenv("CORS_ORIGINS", "").strip()
    if not raw:
        return default_origins
    origins: list[str] = []
    for entry in raw.split(","):
        cleaned = entry.strip().rstrip("/")
        if not cleaned:
            continue
        if "://" not in cleaned and cleaned != "*":
            cleaned = f"https://{cleaned}"
        if cleaned not in origins:
            origins.append(cleaned)
    return origins or default_origins


project_root = Path(__file__).resolve().parents[1]
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

# Set YOLO_CONFIG_DIR and conservative CPU thread defaults before importing Ultralytics / torch
yolo_config_dir = _resolve_dir_env("YOLO_CONFIG_DIR", project_root / "results" / "ultralytics_config")
yolo_config_dir.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("YOLO_CONFIG_DIR", str(yolo_config_dir))
_default_torch_threads = str(_env_positive_int("TORCH_NUM_THREADS", 2))
os.environ.setdefault("OMP_NUM_THREADS", _default_torch_threads)
os.environ.setdefault("MKL_NUM_THREADS", _default_torch_threads)
os.environ.setdefault("OPENBLAS_NUM_THREADS", _default_torch_threads)

from src.traffic_analysis import (  # noqa: E402
    InvalidJobIdError,
    MalformedAnalyticsFileError,
    assess_location_congestion,
    get_detection_job_analytics,
    list_detection_jobs,
)
from src.vehicle_detection import (  # noqa: E402
    InvalidDetectionJobIdError,
    MalformedDetectionOutputError,
    assess_detection_congestion,
    process_video,
)

app = FastAPI(title="AI Traffic Flow Optimization API")

# ---------------------------------------------------------------------------
# Additional mounts and imports for Vehicle Detection functionality
# ---------------------------------------------------------------------------
# Serve sample raw videos (dataset/raw_videos/Dataset) via a dedicated endpoint
# and serve detection output (annotated frames) via static files.

# Directory containing the three raw sample videos
sample_videos_dir = _resolve_dir_env("SAMPLE_VIDEOS_DIR", project_root / "dataset" / "raw_videos" / "Dataset")
sample_videos_dir.mkdir(parents=True, exist_ok=True)

# Directory where detection job outputs (frames, annotated images) will be stored
# Re-use the existing results/detections folder (or configured DETECTIONS_DIR); create if missing.
job_outputs_dir = _resolve_dir_env("DETECTIONS_DIR", project_root / "results" / "detections")
job_outputs_dir.mkdir(parents=True, exist_ok=True)

# Directory where uploaded videos are stored
uploads_dir = _resolve_dir_env("UPLOADS_DIR", project_root / "results" / "uploads")
uploads_dir.mkdir(parents=True, exist_ok=True)

# Expose the detection output folder as static files under /detection_output
app.mount("/detection_output", StaticFiles(directory=str(job_outputs_dir)), name="detection_output")

# CORS for frontend dev server and configured deployment origins
cors_origins = _parse_cors_origins()
cors_origin_regex = os.getenv("CORS_ORIGIN_REGEX", "").strip() or None
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_origin_regex=cors_origin_regex,
    allow_credentials=("*" not in cors_origins),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static directory for video files
video_dir = project_root / "results" / "final_demo"
if not video_dir.is_dir():
    # ensure the directory exists for mounting (even if empty)
    video_dir.mkdir(parents=True, exist_ok=True)
# Mount static directory for raw sample videos
app.mount("/sample_videos", StaticFiles(directory=str(sample_videos_dir)), name="sample_videos")


# Helper functions
def load_json(file_path: Path):
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail=f"File not found: {file_path.name}")
    try:
        return json.loads(file_path.read_text())
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error reading JSON {file_path.name}: {e}")

def load_csv(file_path: Path):
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail=f"File not found: {file_path.name}")
    try:
        with file_path.open(newline='') as f:
            reader = csv.DictReader(f)
            return list(reader)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error reading CSV {file_path.name}: {e}")

# Endpoints
@app.get("/api/health")
def health():
    return {"status": "ok"}

@app.get("/api/detections")
def detections():
    # detection summary JSON
    summary_path = project_root / "results" / "detection" / "detection_summary.json"
    counts_path = project_root / "results" / "detection" / "vehicle_counts.csv"
    summary = load_json(summary_path)
    counts = load_csv(counts_path)
    return {"summary": summary, "vehicle_counts": counts}

@app.get("/api/traffic")
def traffic():
    summary_path = project_root / "results" / "traffic_analysis" / "traffic_summary.json"
    density_path = project_root / "results" / "traffic_analysis" / "traffic_density.csv"
    summary = load_json(summary_path)
    density = load_csv(density_path)
    return {"traffic_summary": summary, "traffic_density": density}

@app.get("/api/metrics")
def metrics():
    # validation summary (model metrics)
    metrics_path = project_root / "results" / "yolo_training" / "stage_1" / "validation_summary.json"
    return load_json(metrics_path)

_DEMO_VIDEO_FILENAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*\.mp4$", re.IGNORECASE)
_DEMO_VIDEO_ORDER = {
    "fixed_time_simulation_h264.mp4": 0,
    "adaptive_simulation_h264.mp4": 1,
    "traffic_optimization_comparison_h264.mp4": 2,
}


def _resolve_demo_video(filename: str) -> tuple[str, Path]:
    safe_name = _validate_safe_filename(filename)
    if not _DEMO_VIDEO_FILENAME_PATTERN.match(safe_name):
        raise HTTPException(status_code=400, detail="Invalid video filename.")

    if not video_dir.is_dir():
        raise HTTPException(status_code=404, detail="Video directory not found")

    video_root = video_dir.resolve()
    target = (video_root / safe_name).resolve()
    if target.parent != video_root or not target.is_file():
        raise HTTPException(status_code=404, detail="Video not found")
    return safe_name, target


@app.get("/api/videos")
def videos():
    # list only the H.264 converted MP4 files (suffix _h264.mp4)
    if not video_dir.is_dir():
        raise HTTPException(status_code=404, detail="Video directory not found")
    # filter for files ending with '_h264.mp4' in consistent display order
    video_files = sorted(
        (f.name for f in video_dir.glob("*_h264.mp4") if f.is_file()),
        key=lambda name: (_DEMO_VIDEO_ORDER.get(name, 99), name),
    )
    if not video_files:
        raise HTTPException(status_code=404, detail="No H.264 video files found")
    urls = [f"/api/video/{name}" for name in video_files]
    return {"videos": urls}

# DEBUG endpoint – shows the absolute path FastAPI uses for video_dir
@app.get("/debug/video_dir")
def debug_video_dir():
    return {"video_dir": str(video_dir)}

# Stream a validated video file from results/final_demo
@app.get("/api/video/{filename}")
def get_video(filename: str):
    safe_name, file_path = _resolve_demo_video(filename)
    return FileResponse(
        path=str(file_path),
        media_type="video/mp4",
        headers={"Content-Disposition": f'inline; filename="{safe_name}"'},
    )

# ---------------------------------------------------------------------------
# Sample video endpoints
# ---------------------------------------------------------------------------

@app.get("/api/sample-videos")
def sample_videos_endpoint():
    """Return metadata for the three raw sample videos.
    Only includes files that actually exist on disk.
    """
    allowed = {
        "day.mp4": "Day",
        "night.mp4": "Night",
        "rain.mp4": "Rain",
    }
    videos = []
    for fname, title in allowed.items():
        file_path = sample_videos_dir / fname
        if file_path.is_file():
            videos.append({
                "name": title,
                "filename": fname,
                "url": f"/api/sample-video/{fname}"
            })
    return {"videos": videos}

@app.get("/api/sample-video/{filename}")
def get_sample_video_endpoint(filename: str):
    """Serve a raw sample video if it is one of the allowed files.
    Returns 404 for any other filename or if the file is missing.
    """
    allowed = {"day.mp4", "night.mp4", "rain.mp4"}
    if filename not in allowed:
        raise HTTPException(status_code=404, detail="Sample video not found")
    file_path = sample_videos_dir / filename
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="Sample video not found")
    return FileResponse(path=str(file_path), media_type="video/mp4", headers={"Content-Disposition": f"inline; filename={filename}"})

# ---------------------------------------------------------------------------
# Video upload endpoint (no YOLO processing yet)
# ---------------------------------------------------------------------------

@app.post("/api/upload-video")
async def upload_video(file: UploadFile = File(...)):
    """Accept a video file upload, validate, store it safely.

    Returns JSON with success flag, generated filename, original filename, and size.
    """
    # Ensure multipart support is available
    if multipart is None:
        raise HTTPException(status_code=500, detail="python-multipart is not installed; required for file uploads.")

    # Validate file extension
    allowed_exts = {".mp4", ".avi", ".mov", ".mkv"}
    ext = Path(file.filename).suffix.lower()
    if ext not in allowed_exts:
        raise HTTPException(status_code=400, detail="Invalid video format. Allowed: .mp4, .avi, .mov, .mkv")

    # Maximum allowed upload size (default 200 MB, overridable via MAX_UPLOAD_MB)
    max_upload_mb = _env_positive_int("MAX_UPLOAD_MB", 200)
    MAX_SIZE = max_upload_mb * 1024 * 1024  # bytes

    # Prepare upload directory
    uploads_dir.mkdir(parents=True, exist_ok=True)

    # Generate a unique filename to avoid overwrites
    unique_name = f"{uuid.uuid4().hex}{ext}"
    dest_path = uploads_dir / unique_name

    total_bytes = 0
    try:
        with dest_path.open("wb") as out_file:
            while True:
                chunk = await file.read(1024 * 1024)  # read in 1 MiB chunks
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > MAX_SIZE:
                    # Cleanup partially written file
                    out_file.close()
                    dest_path.unlink(missing_ok=True)
                    raise HTTPException(
                        status_code=413,
                        detail=f"File too large. Maximum size is {max_upload_mb} MB.",
                    )
                out_file.write(chunk)
    finally:
        await file.close()

    if total_bytes == 0:
        # Remove empty file if created
        dest_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    return {
        "success": True,
        "filename": unique_name,
        "original_filename": file.filename,
        "file_size": total_bytes,
    }


# ---------------------------------------------------------------------------
# Vehicle Detection & Counting background job endpoints
# ---------------------------------------------------------------------------

ALLOWED_SAMPLE_VIDEOS = {"day.mp4", "night.mp4", "rain.mp4"}
ALLOWED_UPLOAD_EXTS = {".mp4", ".avi", ".mov", ".mkv"}
_JOB_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{4,64}$")

DEFAULT_MAX_PENDING_JOBS = 2
DEFAULT_MAX_JOB_HISTORY = 25

_JOBS_LOCK = threading.Lock()
# Serialize video inference + FFmpeg transcoding so simultaneous requests cannot spike RAM.
_INFERENCE_LOCK = threading.Lock()
_DETECTION_JOBS: Dict[str, Dict[str, Any]] = {}


def _prune_finished_jobs_locked() -> None:
    """Keep bounded in-memory job records (completed jobs remain readable via summary.json)."""
    max_history = _env_positive_int("MAX_JOB_HISTORY", DEFAULT_MAX_JOB_HISTORY)
    if len(_DETECTION_JOBS) <= max_history:
        return
    finished_keys = [
        jid
        for jid, rec in _DETECTION_JOBS.items()
        if rec.get("status") in ("completed", "failed")
    ]
    excess = len(_DETECTION_JOBS) - max_history
    for jid in finished_keys[:excess]:
        _DETECTION_JOBS.pop(jid, None)


class VehicleDetectionRunRequest(BaseModel):
    source_type: Literal["sample", "upload"]
    filename: str = Field(..., min_length=1, max_length=255)
    confidence: float = Field(default=0.25, gt=0.0, le=1.0)
    frame_stride: Literal[1, 2, 3] = 2


def _validate_safe_filename(filename: str) -> str:
    cleaned = filename.strip()
    if (
        not cleaned
        or "/" in cleaned
        or "\\" in cleaned
        or ".." in cleaned
        or Path(cleaned).name != cleaned
    ):
        raise HTTPException(status_code=400, detail="Invalid filename.")
    return cleaned


def _resolve_detection_video(source_type: str, filename: str) -> Path:
    safe_name = _validate_safe_filename(filename)
    if source_type == "sample":
        if safe_name not in ALLOWED_SAMPLE_VIDEOS:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid sample video '{safe_name}'. Allowed: {sorted(ALLOWED_SAMPLE_VIDEOS)}",
            )
        target = (sample_videos_dir / safe_name).resolve()
        if target.parent != sample_videos_dir.resolve() or not target.is_file():
            raise HTTPException(status_code=404, detail=f"Sample video not found: {safe_name}")
        return target

    if source_type == "upload":
        if Path(safe_name).suffix.lower() not in ALLOWED_UPLOAD_EXTS:
            raise HTTPException(
                status_code=400,
                detail="Invalid uploaded video format. Allowed: .mp4, .avi, .mov, .mkv",
            )
        uploads_root = uploads_dir.resolve()
        target = (uploads_root / safe_name).resolve()
        if target.parent != uploads_root or not target.is_file():
            raise HTTPException(status_code=404, detail=f"Uploaded video not found: {safe_name}")
        return target

    raise HTTPException(status_code=400, detail="Invalid source_type. Expected 'sample' or 'upload'.")


def _update_job(job_id: str, **updates: Any) -> None:
    with _JOBS_LOCK:
        if job_id in _DETECTION_JOBS:
            _DETECTION_JOBS[job_id].update(updates)
            _DETECTION_JOBS[job_id]["updated_at"] = datetime.now(timezone.utc).isoformat()


def _run_detection_job(
    job_id: str,
    video_path: Path,
    confidence: float,
    frame_stride: int,
) -> None:
    def on_progress(pct: float, current_frame: int, total_frames: int, unique_count: int) -> None:
        _update_job(
            job_id,
            status="processing",
            progress=round(float(pct), 2),
            processed_frames=int(current_frame),
            total_frames=int(total_frames),
            unique_vehicles_so_far=int(unique_count),
        )

    with _INFERENCE_LOCK:
        _update_job(job_id, status="processing", progress=1.0)
        try:
            summary = process_video(
                video_path=video_path,
                output_dir=job_outputs_dir / job_id,
                job_id=job_id,
                frame_stride=frame_stride,
                conf=confidence,
                progress_callback=on_progress,
            )
            _update_job(
                job_id,
                status="completed",
                progress=100.0,
                summary=summary,
                annotated_video_url=f"/detection_output/{job_id}/annotated.mp4",
                counts_csv_url=f"/detection_output/{job_id}/counts.csv",
                summary_json_url=f"/detection_output/{job_id}/summary.json",
                error=None,
            )
        except Exception as exc:
            _update_job(
                job_id,
                status="failed",
                error=str(exc),
            )
        finally:
            gc.collect()


@app.post("/api/vehicle-detection/run")
def run_vehicle_detection(
    payload: VehicleDetectionRunRequest,
    background_tasks: BackgroundTasks,
):
    """Queue a background YOLO11s vehicle detection and unique counting job."""
    video_path = _resolve_detection_video(payload.source_type, payload.filename)
    job_id = uuid.uuid4().hex[:12]
    now = datetime.now(timezone.utc).isoformat()

    job_record: Dict[str, Any] = {
        "job_id": job_id,
        "status": "queued",
        "progress": 0.0,
        "processed_frames": 0,
        "total_frames": 0,
        "unique_vehicles_so_far": 0,
        "source_type": payload.source_type,
        "filename": payload.filename,
        "confidence": payload.confidence,
        "frame_stride": payload.frame_stride,
        "created_at": now,
        "updated_at": now,
        "error": None,
        "summary": None,
        "annotated_video_url": None,
        "counts_csv_url": None,
        "summary_json_url": None,
    }

    max_pending = _env_positive_int("MAX_PENDING_DETECTION_JOBS", DEFAULT_MAX_PENDING_JOBS)
    with _JOBS_LOCK:
        active_jobs = sum(
            1
            for rec in _DETECTION_JOBS.values()
            if rec.get("status") in ("queued", "processing")
        )
        if active_jobs >= max_pending:
            raise HTTPException(
                status_code=429,
                detail="Vehicle detection worker is busy. Please wait for the current job to finish.",
            )
        _DETECTION_JOBS[job_id] = job_record
        _prune_finished_jobs_locked()

    background_tasks.add_task(
        _run_detection_job,
        job_id,
        video_path,
        payload.confidence,
        payload.frame_stride,
    )

    return {
        "job_id": job_id,
        "status": "queued",
        "progress": 0.0,
        "source_type": payload.source_type,
        "filename": payload.filename,
        "confidence": payload.confidence,
        "frame_stride": payload.frame_stride,
        "status_url": f"/api/vehicle-detection/status/{job_id}",
    }


def _load_completed_job_status_from_disk(job_id: str) -> Optional[Dict[str, Any]]:
    """Load completed job status from summary.json on disk without holding _JOBS_LOCK."""
    disk_dir = (job_outputs_dir / job_id).resolve()
    summary_file = disk_dir / "summary.json"
    if disk_dir.parent == job_outputs_dir.resolve() and summary_file.is_file():
        summary = load_json(summary_file)
        video_info = summary.get("video_info", {})
        counts = summary.get("counts", {})
        return {
            "job_id": job_id,
            "status": "completed",
            "progress": 100.0,
            "processed_frames": video_info.get("total_frames", 0),
            "total_frames": video_info.get("total_frames", 0),
            "unique_vehicles_so_far": counts.get("total_unique_vehicles", 0),
            "source_type": None,
            "filename": summary.get("source_video"),
            "confidence": summary.get("settings", {}).get("conf"),
            "frame_stride": summary.get("settings", {}).get("frame_stride"),
            "created_at": None,
            "updated_at": None,
            "error": None,
            "summary": summary,
            "annotated_video_url": f"/detection_output/{job_id}/annotated.mp4",
            "counts_csv_url": f"/detection_output/{job_id}/counts.csv",
            "summary_json_url": f"/detection_output/{job_id}/summary.json",
        }
    return None


@app.get("/api/vehicle-detection/status/{job_id}")
async def get_vehicle_detection_status(job_id: str):
    """Return status, progress percentage, error details, or final summary for a job."""
    if not _JOB_ID_PATTERN.match(job_id):
        raise HTTPException(status_code=400, detail="Invalid job_id format.")

    with _JOBS_LOCK:
        job = _DETECTION_JOBS.get(job_id)
        if job is not None:
            return dict(job)

    # Offload blocking disk fallback I/O to threadpool without holding _JOBS_LOCK.
    disk_job = await run_in_threadpool(_load_completed_job_status_from_disk, job_id)
    if disk_job is not None:
        return disk_job

    raise HTTPException(status_code=404, detail=f"Vehicle detection job '{job_id}' not found.")


@app.get("/api/vehicle-detection/congestion/{job_id}")
def get_vehicle_detection_congestion(
    job_id: str,
    latitude: Optional[float] = Query(default=None, ge=-90.0, le=90.0),
    longitude: Optional[float] = Query(default=None, ge=-180.0, le=180.0),
    address: Optional[str] = Query(default=None, max_length=500),
):
    """Assess video traffic activity and optional TomTom congestion for a completed detection job."""
    try:
        return assess_detection_congestion(
            job_id=job_id,
            detections_dir=job_outputs_dir,
            latitude=latitude,
            longitude=longitude,
            address=address,
        )
    except InvalidDetectionJobIdError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except (MalformedDetectionOutputError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc))


# ---------------------------------------------------------------------------
# Location-based Traffic Congestion Assessment endpoint
# ---------------------------------------------------------------------------


class LocationCongestionRequest(BaseModel):
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    address: Optional[str] = Field(default=None, max_length=500)
    location_name: Optional[str] = Field(default=None, max_length=500)

    @field_validator("latitude", "longitude")
    @classmethod
    def check_finite(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("Coordinate must be a finite number.")
        return value


@app.post("/api/location/congestion")
def location_congestion(payload: LocationCongestionRequest):
    """Assess location traffic context using OpenStreetMap road data and project baselines."""
    resolved_address = payload.address if payload.address else payload.location_name
    try:
        return assess_location_congestion(
            latitude=payload.latitude,
            longitude=payload.longitude,
            address=resolved_address,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


# ---------------------------------------------------------------------------
# Traffic Analytics endpoints (YOLO detection jobs + TomTom congestion)
# ---------------------------------------------------------------------------


@app.get("/api/traffic-analytics/jobs")
def traffic_analytics_jobs():
    """List completed YOLO detection jobs available for traffic analytics."""
    return list_detection_jobs(detections_dir=job_outputs_dir)


@app.get("/api/traffic-analytics/jobs/{job_id}")
def traffic_analytics_job_detail(
    job_id: str,
    latitude: Optional[float] = Query(default=None, ge=-90.0, le=90.0),
    longitude: Optional[float] = Query(default=None, ge=-180.0, le=180.0),
    address: Optional[str] = Query(default=None, max_length=500),
):
    """Return video-derived analytics for a detection job plus optional TomTom live congestion."""
    try:
        return get_detection_job_analytics(
            job_id=job_id,
            detections_dir=job_outputs_dir,
            latitude=latitude,
            longitude=longitude,
            address=address,
        )
    except InvalidJobIdError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except (MalformedAnalyticsFileError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc))
