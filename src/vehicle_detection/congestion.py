"""Video-based traffic activity and TomTom-backed congestion assessment for detection jobs.

Measurement integrity rules:
- Video detection + IoUCentroidTracker yields vehicle counts, active frame presence,
  observation rates, and pixel-space track persistence; it does NOT yield calibrated
  physical speed (km/h), queue length (m), or spatial road density (veh/km/ln).
- Congestion levels (LOW, MODERATE, HIGH, SEVERE) are assigned ONLY when valid road
  coordinates yield confident TomTom Flow Segment Data observations.
- Never classifies road congestion from unique counts, peak/frame, or avg/frame alone.
"""

from __future__ import annotations

import csv
import json
import math
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from src.traffic_analysis.location_congestion import (
    DEFAULT_MIN_TOMTOM_CONFIDENCE,
    TOMTOM_PROVIDER_NAME,
    fetch_tomtom_traffic,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DETECTIONS_DIR = PROJECT_ROOT / "results" / "detections"
_JOB_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{4,64}$")

CONGESTION_THRESHOLDS = {
    "low": "speed_ratio >= 0.80",
    "moderate": "0.60 <= speed_ratio < 0.80",
    "high": "0.30 <= speed_ratio < 0.60",
    "severe": "speed_ratio < 0.30 or confirmed roadClosure",
    "formula": "congestion_score = round((1 - min(currentSpeed / freeFlowSpeed, 1.0)) * 100); 100 if roadClosure is true.",
}


class InvalidDetectionJobIdError(ValueError):
    """Raised when a detection job_id fails safety validation."""


class MalformedDetectionOutputError(ValueError):
    """Raised when a detection job summary.json is malformed."""


def _validate_job_id(job_id: str) -> str:
    if not isinstance(job_id, str):
        raise InvalidDetectionJobIdError("Invalid job_id format.")
    cleaned = job_id.strip()
    if (
        not cleaned
        or "/" in cleaned
        or "\\" in cleaned
        or ".." in cleaned
        or not _JOB_ID_PATTERN.match(cleaned)
    ):
        raise InvalidDetectionJobIdError("Invalid job_id format.")
    return cleaned


def _safe_int(value: Any) -> Optional[int]:
    if value is None or isinstance(value, bool):
        return None
    try:
        num = int(value)
    except (TypeError, ValueError):
        return None
    return num if num >= 0 else None


def _safe_float(value: Any) -> Optional[float]:
    if value is None or isinstance(value, bool):
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(num) or num < 0.0:
        return None
    return num


def _extract_csv_activity(counts_csv_path: Path, step_duration_s: Optional[float]) -> Dict[str, Any]:
    """Compute non-fabricated activity statistics from counts.csv if present."""
    if not counts_csv_path.is_file():
        return {
            "csv_status": "missing",
            "valid_rows": 0,
            "skipped_rows": 0,
            "frames_with_vehicles_csv": None,
            "total_raw_detections": None,
            "tracked_vehicles_with_dwell": 0,
            "mean_track_dwell_s": None,
            "warning": "counts.csv not found; frame-level activity details are limited to summary.json.",
        }

    try:
        with counts_csv_path.open("r", newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            fieldnames = set(reader.fieldnames or [])
            if not {"frame_index", "timestamp_s", "frame_vehicle_count"}.issubset(fieldnames):
                return {
                    "csv_status": "malformed",
                    "valid_rows": 0,
                    "skipped_rows": 0,
                    "frames_with_vehicles_csv": None,
                    "total_raw_detections": None,
                    "tracked_vehicles_with_dwell": 0,
                    "mean_track_dwell_s": None,
                    "warning": "counts.csv is missing required frame columns.",
                }

            valid_rows = 0
            skipped_rows = 0
            frames_with_vehicles = 0
            raw_detections_sum = 0
            has_raw_col = "raw_detections" in fieldnames
            track_timestamps: Dict[str, List[float]] = defaultdict(list)

            for row in reader:
                frame_idx = _safe_int(row.get("frame_index"))
                ts = _safe_float(row.get("timestamp_s"))
                frame_cnt = _safe_int(row.get("frame_vehicle_count"))
                if frame_idx is None or ts is None or frame_cnt is None:
                    skipped_rows += 1
                    continue

                valid_rows += 1
                if frame_cnt > 0:
                    frames_with_vehicles += 1

                if has_raw_col:
                    rd = _safe_int(row.get("raw_detections"))
                    if rd is not None:
                        raw_detections_sum += rd

                active_raw = row.get("active_track_ids")
                if isinstance(active_raw, str) and active_raw.strip():
                    for tid in active_raw.split(";"):
                        cleaned_tid = tid.strip()
                        if cleaned_tid:
                            track_timestamps[cleaned_tid].append(ts)
    except Exception as exc:
        return {
            "csv_status": "malformed",
            "valid_rows": 0,
            "skipped_rows": 0,
            "frames_with_vehicles_csv": None,
            "total_raw_detections": None,
            "tracked_vehicles_with_dwell": 0,
            "mean_track_dwell_s": None,
            "warning": f"Failed to parse counts.csv: {exc}",
        }

    if valid_rows == 0:
        status = "malformed" if skipped_rows > 0 else "empty"
        return {
            "csv_status": status,
            "valid_rows": 0,
            "skipped_rows": skipped_rows,
            "frames_with_vehicles_csv": None,
            "total_raw_detections": None,
            "tracked_vehicles_with_dwell": 0,
            "mean_track_dwell_s": None,
            "warning": "counts.csv contained no valid frame rows.",
        }

    dwell_values: List[float] = []
    pad_s = step_duration_s if (step_duration_s is not None and step_duration_s > 0) else 0.0
    for ts_list in track_timestamps.values():
        if ts_list:
            dwell = max(ts_list) - min(ts_list) + pad_s
            dwell_values.append(dwell)

    mean_dwell = round(sum(dwell_values) / len(dwell_values), 2) if dwell_values else None
    csv_status = "partial" if skipped_rows > 0 else "available"
    warning = f"Skipped {skipped_rows} malformed row(s) in counts.csv." if skipped_rows > 0 else None

    return {
        "csv_status": csv_status,
        "valid_rows": valid_rows,
        "skipped_rows": skipped_rows,
        "frames_with_vehicles_csv": frames_with_vehicles,
        "total_raw_detections": raw_detections_sum if has_raw_col else None,
        "tracked_vehicles_with_dwell": len(dwell_values),
        "mean_track_dwell_s": mean_dwell,
        "warning": warning,
    }


def assess_detection_congestion(
    job_id: str,
    *,
    detections_dir: Path = DEFAULT_DETECTIONS_DIR,
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
    address: Optional[str] = None,
    tomtom_api_key: Optional[str] = None,
    min_confidence: float = DEFAULT_MIN_TOMTOM_CONFIDENCE,
    http_get: Optional[Callable[..., Any]] = None,
    utc_now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Assess video traffic activity + optional TomTom road-segment congestion for a detection job."""
    safe_id = _validate_job_id(job_id)

    if (latitude is None) != (longitude is None):
        raise ValueError("Both latitude and longitude must be provided together.")
    if latitude is not None and not (math.isfinite(latitude) and -90.0 <= latitude <= 90.0):
        raise ValueError(f"latitude must be between -90 and 90; got {latitude}")
    if longitude is not None and not (math.isfinite(longitude) and -180.0 <= longitude <= 180.0):
        raise ValueError(f"longitude must be between -180 and 180; got {longitude}")

    if not detections_dir.is_dir():
        raise FileNotFoundError(f"Detections directory not found: {detections_dir}")

    root = detections_dir.resolve()
    job_dir = (root / safe_id).resolve()
    if job_dir.parent != root or not job_dir.is_dir():
        raise FileNotFoundError(f"Detection job '{safe_id}' not found.")

    summary_path = job_dir / "summary.json"
    if not summary_path.is_file():
        raise FileNotFoundError(f"summary.json not found for detection job '{safe_id}'.")

    try:
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise MalformedDetectionOutputError(
            f"Malformed summary.json for job '{safe_id}': {exc}"
        ) from exc

    if not isinstance(summary, dict):
        raise MalformedDetectionOutputError(
            f"Malformed summary.json for job '{safe_id}': root value must be an object."
        )

    counts = summary.get("counts") if isinstance(summary.get("counts"), dict) else {}
    video_info = summary.get("video_info") if isinstance(summary.get("video_info"), dict) else {}
    settings = summary.get("settings") if isinstance(summary.get("settings"), dict) else {}

    fps = _safe_float(video_info.get("fps"))
    frame_stride = _safe_int(settings.get("frame_stride"))
    processed_frames = _safe_int(video_info.get("processed_frames"))
    total_frames = _safe_int(video_info.get("total_frames"))
    duration_s = _safe_float(video_info.get("duration_s"))

    step_duration_s = (frame_stride / fps) if (frame_stride and fps and fps > 0) else None
    csv_activity = _extract_csv_activity(job_dir / "counts.csv", step_duration_s=step_duration_s)

    total_unique = _safe_int(counts.get("total_unique_vehicles"))
    peak_per_frame = _safe_int(counts.get("peak_vehicles_per_frame"))
    avg_per_frame = _safe_float(counts.get("avg_vehicles_per_frame"))
    frames_with_vehicles = _safe_int(counts.get("frames_with_vehicles"))
    if frames_with_vehicles is None:
        frames_with_vehicles = csv_activity["frames_with_vehicles_csv"]
    line_crossed_count = _safe_int(counts.get("line_crossed_count"))

    denom_frames = processed_frames if (processed_frames and processed_frames > 0) else (
        csv_activity["valid_rows"] if csv_activity["valid_rows"] > 0 else None
    )
    presence_ratio = (
        round(frames_with_vehicles / denom_frames, 4)
        if (frames_with_vehicles is not None and denom_frames)
        else None
    )
    presence_pct = round(presence_ratio * 100.0, 1) if presence_ratio is not None else None

    vehicles_per_minute = (
        round((total_unique / duration_s) * 60.0, 2)
        if (total_unique is not None and duration_s is not None and duration_s > 0.0)
        else None
    )

    peak_to_avg_ratio = (
        round(peak_per_frame / avg_per_frame, 2)
        if (peak_per_frame is not None and avg_per_frame is not None and avg_per_frame > 0.0)
        else None
    )

    video_activity = {
        "metric_scope": "video_detection_only",
        "source_video": summary.get("source_video"),
        "total_unique_vehicles": total_unique,
        "peak_vehicles_per_frame": peak_per_frame,
        "avg_vehicles_per_frame": avg_per_frame,
        "peak_to_avg_ratio": peak_to_avg_ratio,
        "frames_with_vehicles": frames_with_vehicles,
        "processed_frames": denom_frames,
        "total_frames": total_frames,
        "duration_s": duration_s,
        "vehicle_presence_ratio": presence_ratio,
        "vehicle_presence_pct": presence_pct,
        "unique_vehicles_per_minute": vehicles_per_minute,
        "total_raw_detections": csv_activity["total_raw_detections"],
        "tracked_vehicles_with_dwell": csv_activity["tracked_vehicles_with_dwell"],
        "mean_track_dwell_s": csv_activity["mean_track_dwell_s"],
        "line_crossed_count": line_crossed_count,
        "counts_csv_status": csv_activity["csv_status"],
        "counts_csv_warning": csv_activity["warning"],
    }

    measurement_gaps = {
        "physical_speed_kmh": {
            "available": False,
            "status": "insufficient_data",
            "reason": "Tracker operates in uncalibrated pixel coordinates without camera homography or pixels-per-meter scale.",
        },
        "queue_length_m": {
            "available": False,
            "status": "insufficient_data",
            "reason": "Queue length cannot be measured without stop-line calibration, lane boundaries, and world-coordinate projection.",
        },
        "spatial_density_veh_per_km_ln": {
            "available": False,
            "status": "insufficient_data",
            "reason": "Spatial traffic density requires calibrated visible road-segment length and lane count, which are unavailable from video alone.",
        },
        "line_crossing_count": {
            "available": line_crossed_count is not None,
            "status": "available" if line_crossed_count is not None else "insufficient_data",
            "value": line_crossed_count,
            "reason": (
                "Measured via virtual CountingLine intersection."
                if line_crossed_count is not None
                else "CountingLine helper exists in tracker.py but is not enabled in the default detection pipeline."
            ),
        },
    }

    if latitude is None or longitude is None:
        tomtom_section = {
            "available": False,
            "status": "insufficient_data",
            "provider": TOMTOM_PROVIDER_NAME,
            "metric_scope": "tomtom_road_segment",
            "location": None,
            "observed_at": None,
            "current_speed_kmh": None,
            "free_flow_speed_kmh": None,
            "speed_ratio": None,
            "congestion_score": None,
            "congestion_level": None,
            "confidence": None,
            "min_confidence_required": min_confidence,
            "road_closure": None,
            "reason": (
                "No valid road coordinates were provided for TomTom live road-segment traffic lookup."
            ),
            "thresholds": CONGESTION_THRESHOLDS,
        }
        congestion_status = "insufficient_data"
        congestion_level = None
        congestion_score = None
        classification_basis = "insufficient_data"
        overall_reason = (
            "Insufficient data to classify congestion: video detection measures vehicle counts and "
            "frame presence, but cannot measure physical speed, queue length, or spatial density; "
            "no valid road location coordinates are selected for TomTom live speed measurements."
        )
    else:
        live = fetch_tomtom_traffic(
            latitude=float(latitude),
            longitude=float(longitude),
            api_key=tomtom_api_key,
            min_confidence=min_confidence,
            http_get=http_get,
            utc_now=utc_now,
        )
        tomtom_available = bool(live.get("available"))
        tomtom_section = {
            "available": tomtom_available,
            "status": "available" if tomtom_available else "insufficient_data",
            "upstream_status": live.get("status"),
            "provider": live.get("provider") or TOMTOM_PROVIDER_NAME,
            "metric_scope": "tomtom_road_segment",
            "location": {
                "latitude": round(float(latitude), 6),
                "longitude": round(float(longitude), 6),
                "address": address.strip() if isinstance(address, str) and address.strip() else None,
            },
            "observed_at": live.get("observed_at"),
            "current_speed_kmh": live.get("current_speed_kmh"),
            "free_flow_speed_kmh": live.get("free_flow_speed_kmh"),
            "speed_ratio": live.get("speed_ratio"),
            "congestion_score": live.get("congestion_score"),
            "congestion_level": live.get("congestion_level"),
            "confidence": live.get("confidence"),
            "min_confidence_required": live.get("min_confidence_required", min_confidence),
            "road_closure": live.get("road_closure"),
            "scope_note": live.get("scope_note"),
            "reason": live.get("error") or live.get("note"),
            "thresholds": CONGESTION_THRESHOLDS,
        }
        if tomtom_available:
            congestion_status = "available"
            congestion_level = live["congestion_level"]
            congestion_score = live["congestion_score"]
            classification_basis = "tomtom_road_segment_speed"
            overall_reason = (
                f"Classified as {congestion_level} (score {congestion_score}/100) using TomTom live "
                f"road-segment flow (current {live['current_speed_kmh']} km/h vs free-flow "
                f"{live['free_flow_speed_kmh']} km/h, speed ratio {live['speed_ratio']}, "
                f"confidence {live['confidence']}). Video detection counts and activity are shown separately "
                "because uncalibrated video does not measure physical speed or queue length."
            )
        else:
            congestion_status = "insufficient_data"
            congestion_level = None
            congestion_score = None
            classification_basis = "insufficient_data"
            tomtom_msg = live.get("error") or live.get("note") or "TomTom traffic flow was unavailable."
            overall_reason = (
                f"Insufficient data to classify congestion: {tomtom_msg} "
                "Video vehicle counts alone cannot classify congestion without speed, queue length, or spatial density."
            )

    return {
        "job_id": safe_id,
        "assessment": {
            "status": congestion_status,
            "congestion_level": congestion_level,
            "congestion_score": congestion_score,
            "classification_basis": classification_basis,
            "reason": overall_reason,
            "count_only_classification_used": False,
        },
        "video_activity": video_activity,
        "measurement_gaps": measurement_gaps,
        "tomtom_road_segment": tomtom_section,
    }
