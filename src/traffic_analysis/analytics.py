"""Analytics aggregation over completed YOLO detection jobs and TomTom live congestion."""

from __future__ import annotations

import csv
import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from .location_congestion import (
    DEFAULT_MIN_TOMTOM_CONFIDENCE,
    TOMTOM_PROVIDER_NAME,
    fetch_tomtom_traffic,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DETECTIONS_DIR = PROJECT_ROOT / "results" / "detections"

CANONICAL_VEHICLE_CLASSES: Tuple[str, ...] = (
    "Hatchback",
    "Sedan",
    "SUV",
    "MUV",
    "Bus",
    "Truck",
    "Three-wheeler",
    "Two-wheeler",
    "LCV",
    "Mini-bus",
    "Tempo-traveller",
    "Bicycle",
    "Van",
)

JOB_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{4,64}$")

CONGESTION_THRESHOLDS = {
    "low": "speed_ratio >= 0.80",
    "moderate": "0.60 <= speed_ratio < 0.80",
    "high": "0.30 <= speed_ratio < 0.60",
    "severe": "speed_ratio < 0.30 or confirmed roadClosure",
    "formula": "congestion_score = round((1 - min(currentSpeed / freeFlowSpeed, 1.0)) * 100); 100 if roadClosure is true.",
}


class InvalidJobIdError(ValueError):
    """Raised when a detection job identifier fails safety validation."""


class MalformedAnalyticsFileError(ValueError):
    """Raised when a required detection summary file is malformed or unreadable."""


def validate_job_id(job_id: str) -> str:
    """Validate detection job_id strictly before touching the filesystem."""
    if not isinstance(job_id, str):
        raise InvalidJobIdError("Invalid job_id format.")
    cleaned = job_id.strip()
    if (
        not cleaned
        or "/" in cleaned
        or "\\" in cleaned
        or ".." in cleaned
        or not JOB_ID_PATTERN.match(cleaned)
    ):
        raise InvalidJobIdError("Invalid job_id format.")
    return cleaned


def _safe_int(value: Any) -> Optional[int]:
    if value is None or isinstance(value, bool):
        return None
    try:
        num = int(value)
    except (TypeError, ValueError):
        return None
    return num if num >= 0 else None


def _safe_float(value: Any, *, allow_negative: bool = False) -> Optional[float]:
    if value is None or isinstance(value, bool):
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(num):
        return None
    if not allow_negative and num < 0.0:
        return None
    return num


def _resolve_ordered_classes(raw_model_classes: Any) -> Tuple[str, ...]:
    if not isinstance(raw_model_classes, dict):
        return CANONICAL_VEHICLE_CLASSES
    ordered: List[str] = []
    seen = set()
    for _, cls_name in sorted(
        raw_model_classes.items(),
        key=lambda item: (int(item[0]) if str(item[0]).isdigit() else 999, str(item[0])),
    ):
        if isinstance(cls_name, str) and cls_name.strip() and cls_name not in seen:
            ordered.append(cls_name)
            seen.add(cls_name)
    for canonical in CANONICAL_VEHICLE_CLASSES:
        if canonical not in seen:
            ordered.append(canonical)
            seen.add(canonical)
    return tuple(ordered)


def _extract_class_counts(
    counts_obj: Dict[str, Any],
    ordered_classes: Tuple[str, ...],
) -> Tuple[List[Dict[str, Any]], bool]:
    all_classes_raw = counts_obj.get("all_classes_counts")
    unique_by_class_raw = counts_obj.get("unique_by_class")

    source_map: Dict[str, Any] = {}
    counts_present = False
    if isinstance(all_classes_raw, dict):
        source_map = all_classes_raw
        counts_present = True
    elif isinstance(unique_by_class_raw, dict):
        source_map = unique_by_class_raw
        counts_present = True

    breakdown: List[Dict[str, Any]] = []
    for cls_name in ordered_classes:
        parsed_val = _safe_int(source_map.get(cls_name)) if counts_present else None
        count_val = parsed_val if parsed_val is not None else 0
        breakdown.append({"vehicle_class": cls_name, "count": count_val})
    return breakdown, counts_present


def _parse_summary_json(summary_path: Path, expected_job_id: str) -> Dict[str, Any]:
    try:
        raw_text = summary_path.read_text(encoding="utf-8")
        payload = json.loads(raw_text)
    except Exception as exc:
        raise MalformedAnalyticsFileError(
            f"Malformed summary.json for job '{expected_job_id}': {exc}"
        ) from exc

    if not isinstance(payload, dict):
        raise MalformedAnalyticsFileError(
            f"Malformed summary.json for job '{expected_job_id}': root value must be a JSON object."
        )

    counts_raw = payload.get("counts")
    counts_obj = counts_raw if isinstance(counts_raw, dict) else {}
    video_raw = payload.get("video_info")
    video_info = video_raw if isinstance(video_raw, dict) else {}
    settings_raw = payload.get("settings")
    settings = settings_raw if isinstance(settings_raw, dict) else {}

    ordered_classes = _resolve_ordered_classes(payload.get("model_classes"))
    class_breakdown, class_counts_available = _extract_class_counts(counts_obj, ordered_classes)

    total_unique = _safe_int(counts_obj.get("total_unique_vehicles"))
    avg_per_frame = _safe_float(counts_obj.get("avg_vehicles_per_frame"))
    peak_per_frame = _safe_int(counts_obj.get("peak_vehicles_per_frame"))
    peak_frame_index = _safe_int(counts_obj.get("peak_frame_index"))
    frames_with_vehicles = _safe_int(counts_obj.get("frames_with_vehicles"))

    warnings: List[str] = []
    if not isinstance(counts_raw, dict):
        warnings.append("summary.json is missing the 'counts' section.")
    elif total_unique is None:
        warnings.append("summary.json is missing 'counts.total_unique_vehicles'.")
    if not class_counts_available:
        warnings.append("summary.json is missing class-wise unique vehicle counts.")

    mtime_iso = datetime.fromtimestamp(
        summary_path.stat().st_mtime, tz=timezone.utc
    ).isoformat()

    return {
        "job_id": str(payload.get("job_id") or expected_job_id),
        "source_video": payload.get("source_video") if isinstance(payload.get("source_video"), str) else None,
        "model_path": payload.get("model_path") if isinstance(payload.get("model_path"), str) else None,
        "updated_at": mtime_iso,
        "settings": {
            "frame_stride": _safe_int(settings.get("frame_stride")),
            "conf": _safe_float(settings.get("conf")),
            "iou": _safe_float(settings.get("iou")),
            "imgsz": _safe_int(settings.get("imgsz")),
        },
        "video_info": {
            "original_resolution": video_info.get("original_resolution"),
            "output_resolution": video_info.get("output_resolution"),
            "fps": _safe_float(video_info.get("fps")),
            "total_frames": _safe_int(video_info.get("total_frames")),
            "processed_frames": _safe_int(video_info.get("processed_frames")),
            "duration_s": _safe_float(video_info.get("duration_s")),
        },
        "summary_counts": {
            "total_unique_vehicles": total_unique,
            "avg_vehicles_per_frame": avg_per_frame,
            "peak_vehicles_per_frame": peak_per_frame,
            "peak_frame_index": peak_frame_index,
            "frames_with_vehicles": frames_with_vehicles,
            "line_crossed_count": _safe_int(counts_obj.get("line_crossed_count")),
        },
        "processing_time_s": _safe_float(payload.get("processing_time_s")),
        "vehicle_classes": list(ordered_classes),
        "class_breakdown": class_breakdown,
        "class_counts_available": class_counts_available,
        "warnings": warnings,
    }


def _parse_counts_csv(counts_csv_path: Path) -> Dict[str, Any]:
    if not counts_csv_path.is_file():
        return {
            "available": False,
            "status": "missing",
            "warning": "counts.csv is missing for this detection job; frame-by-frame trends are unavailable.",
            "points": [],
            "valid_rows": 0,
            "skipped_rows": 0,
        }

    try:
        with counts_csv_path.open("r", newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            fieldnames = set(reader.fieldnames or [])
            required_cols = {"frame_index", "timestamp_s", "frame_vehicle_count"}
            if not required_cols.issubset(fieldnames):
                missing = sorted(required_cols - fieldnames)
                return {
                    "available": False,
                    "status": "malformed",
                    "warning": f"counts.csv is missing required columns: {', '.join(missing)}.",
                    "points": [],
                    "valid_rows": 0,
                    "skipped_rows": 0,
                }

            points: List[Dict[str, Any]] = []
            skipped_rows = 0
            for row in reader:
                frame_index = _safe_int(row.get("frame_index"))
                timestamp_s = _safe_float(row.get("timestamp_s"))
                frame_vehicle_count = _safe_int(row.get("frame_vehicle_count"))
                if frame_index is None or timestamp_s is None or frame_vehicle_count is None:
                    skipped_rows += 1
                    continue

                raw_detections = _safe_int(row.get("raw_detections"))
                cumulative_unique = _safe_int(row.get("cumulative_unique_vehicles"))

                breakdown_obj: Dict[str, int] = {}
                raw_breakdown = row.get("frame_class_breakdown")
                if isinstance(raw_breakdown, str) and raw_breakdown.strip():
                    try:
                        decoded = json.loads(raw_breakdown)
                        if isinstance(decoded, dict):
                            for k, v in decoded.items():
                                iv = _safe_int(v)
                                if iv is not None:
                                    breakdown_obj[str(k)] = iv
                    except Exception:
                        # Preserve the numeric frame counts even if optional JSON cell is malformed
                        breakdown_obj = {}

                points.append(
                    {
                        "frame_index": frame_index,
                        "timestamp_s": timestamp_s,
                        "raw_detections": raw_detections,
                        "frame_vehicle_count": frame_vehicle_count,
                        "cumulative_unique_vehicles": cumulative_unique,
                        "frame_class_breakdown": breakdown_obj,
                    }
                )
    except Exception as exc:
        return {
            "available": False,
            "status": "malformed",
            "warning": f"Failed to parse counts.csv: {exc}",
            "points": [],
            "valid_rows": 0,
            "skipped_rows": 0,
        }

    points.sort(key=lambda item: item["frame_index"])
    valid_rows = len(points)
    if valid_rows == 0:
        status = "malformed" if skipped_rows > 0 else "empty"
        warning = (
            f"counts.csv contained {skipped_rows} malformed rows and no valid frame records."
            if skipped_rows > 0
            else "counts.csv contains no frame records."
        )
        return {
            "available": False,
            "status": status,
            "warning": warning,
            "points": [],
            "valid_rows": 0,
            "skipped_rows": skipped_rows,
        }

    if skipped_rows > 0:
        return {
            "available": True,
            "status": "partial",
            "warning": f"Skipped {skipped_rows} malformed row(s) in counts.csv.",
            "points": points,
            "valid_rows": valid_rows,
            "skipped_rows": skipped_rows,
        }

    return {
        "available": True,
        "status": "available",
        "warning": None,
        "points": points,
        "valid_rows": valid_rows,
        "skipped_rows": 0,
    }


def list_detection_jobs(detections_dir: Path = DEFAULT_DETECTIONS_DIR) -> Dict[str, Any]:
    """Return available completed detection jobs from results/detections."""
    if not detections_dir.is_dir():
        return {"jobs": [], "total_jobs": 0, "skipped_invalid_jobs": []}

    jobs: List[Tuple[float, Dict[str, Any]]] = []
    skipped_invalid: List[Dict[str, str]] = []

    for entry in sorted(detections_dir.iterdir(), key=lambda p: p.name):
        if not entry.is_dir():
            continue
        try:
            safe_id = validate_job_id(entry.name)
        except InvalidJobIdError:
            continue

        summary_path = entry / "summary.json"
        if not summary_path.is_file():
            continue

        try:
            parsed = _parse_summary_json(summary_path, expected_job_id=safe_id)
        except MalformedAnalyticsFileError as exc:
            skipped_invalid.append({"job_id": safe_id, "reason": str(exc)})
            continue

        mtime = summary_path.stat().st_mtime
        jobs.append(
            (
                mtime,
                {
                    "job_id": safe_id,
                    "source_video": parsed["source_video"],
                    "total_unique_vehicles": parsed["summary_counts"]["total_unique_vehicles"],
                    "avg_vehicles_per_frame": parsed["summary_counts"]["avg_vehicles_per_frame"],
                    "peak_vehicles_per_frame": parsed["summary_counts"]["peak_vehicles_per_frame"],
                    "processed_frames": parsed["video_info"]["processed_frames"],
                    "duration_s": parsed["video_info"]["duration_s"],
                    "has_counts_csv": (entry / "counts.csv").is_file(),
                    "updated_at": parsed["updated_at"],
                },
            )
        )

    jobs.sort(key=lambda pair: (-pair[0], pair[1]["job_id"]))
    ordered_jobs = [item for _, item in jobs]
    return {
        "jobs": ordered_jobs,
        "total_jobs": len(ordered_jobs),
        "skipped_invalid_jobs": skipped_invalid,
    }


def build_tomtom_congestion_assessment(
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
    address: Optional[str] = None,
    *,
    tomtom_api_key: Optional[str] = None,
    min_confidence: float = DEFAULT_MIN_TOMTOM_CONFIDENCE,
    http_get: Optional[Callable[..., Any]] = None,
    utc_now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Fetch and classify TomTom congestion using location_congestion without fabricating metrics."""
    if latitude is None and longitude is None:
        return {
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
                "Insufficient data: no map coordinates provided for TomTom road-segment lookup. "
                "Video vehicle counts alone do not measure vehicle speed, road density, or congestion."
            ),
            "thresholds": CONGESTION_THRESHOLDS,
        }

    if latitude is None or longitude is None:
        raise ValueError("Both latitude and longitude must be provided together.")
    if not (math.isfinite(latitude) and -90.0 <= latitude <= 90.0):
        raise ValueError(f"latitude must be between -90 and 90; got {latitude}")
    if not (math.isfinite(longitude) and -180.0 <= longitude <= 180.0):
        raise ValueError(f"longitude must be between -180 and 180; got {longitude}")

    live = fetch_tomtom_traffic(
        latitude=float(latitude),
        longitude=float(longitude),
        api_key=tomtom_api_key,
        min_confidence=min_confidence,
        http_get=http_get,
        utc_now=utc_now,
    )

    is_available = bool(live.get("available"))
    reason = None
    if not is_available:
        reason = live.get("error") or live.get("note") or "Insufficient data from TomTom Traffic Flow API."

    return {
        "available": is_available,
        "status": "available" if is_available else "insufficient_data",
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
        "reason": reason,
        "thresholds": CONGESTION_THRESHOLDS,
    }


def get_detection_job_analytics(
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
    """Load validated job analytics from summary.json + counts.csv plus optional TomTom congestion."""
    safe_id = validate_job_id(job_id)

    # Validate coordinates before reading or running external requests
    if (latitude is None) != (longitude is None):
        raise ValueError("Both latitude and longitude must be provided together.")
    if latitude is not None and not (math.isfinite(latitude) and -90.0 <= latitude <= 90.0):
        raise ValueError(f"latitude must be between -90 and 90; got {latitude}")
    if longitude is not None and not (math.isfinite(longitude) and -180.0 <= longitude <= 180.0):
        raise ValueError(f"longitude must be between -180 and 180; got {longitude}")

    if not detections_dir.is_dir():
        raise FileNotFoundError(f"Detections directory not found: {detections_dir}")

    detections_root = detections_dir.resolve()
    job_dir = (detections_root / safe_id).resolve()
    if job_dir.parent != detections_root or not job_dir.is_dir():
        raise FileNotFoundError(f"Detection job '{safe_id}' not found.")

    summary_path = job_dir / "summary.json"
    if not summary_path.is_file():
        raise FileNotFoundError(f"summary.json not found for detection job '{safe_id}'.")

    parsed_summary = _parse_summary_json(summary_path, expected_job_id=safe_id)
    counts_csv_result = _parse_counts_csv(job_dir / "counts.csv")
    congestion_assessment = build_tomtom_congestion_assessment(
        latitude=latitude,
        longitude=longitude,
        address=address,
        tomtom_api_key=tomtom_api_key,
        min_confidence=min_confidence,
        http_get=http_get,
        utc_now=utc_now,
    )

    warnings = list(parsed_summary["warnings"])
    if counts_csv_result.get("warning"):
        warnings.append(str(counts_csv_result["warning"]))

    return {
        "job": {
            "job_id": parsed_summary["job_id"],
            "source_video": parsed_summary["source_video"],
            "model_path": parsed_summary["model_path"],
            "updated_at": parsed_summary["updated_at"],
            "settings": parsed_summary["settings"],
            "video_info": parsed_summary["video_info"],
            "processing_time_s": parsed_summary["processing_time_s"],
        },
        "video_metrics": {
            "metric_scope": "video_detection_only",
            "note": (
                "Derived strictly from YOLO vehicle detection and tracking on the selected video; "
                "does not directly measure road speed, queue length, or traffic density."
            ),
            "summary": parsed_summary["summary_counts"],
            "vehicle_classes": parsed_summary["vehicle_classes"],
            "class_breakdown": parsed_summary["class_breakdown"],
            "time_series": counts_csv_result["points"],
        },
        "congestion_assessment": congestion_assessment,
        "data_availability": {
            "summary_json": "available" if parsed_summary["class_counts_available"] else "partial",
            "counts_csv": counts_csv_result["status"],
            "counts_csv_valid_rows": counts_csv_result["valid_rows"],
            "counts_csv_skipped_rows": counts_csv_result["skipped_rows"],
            "tomtom_congestion": congestion_assessment["status"],
            "warnings": warnings,
        },
    }
