"""Location-based traffic assessment using TomTom live segment flow and OpenStreetMap context.

Scientific integrity guarantees:
- Live traffic is retrieved exclusively from the TomTom Flow Segment Data API when
  TOMTOM_API_KEY is configured; missing/invalid/low-confidence data yields unavailable
  or insufficient_data without fabricating traffic speeds or congestion levels.
- Provisional congestion thresholds (LOW / MODERATE / HIGH / SEVERE) apply only when
  valid TomTom speed/closure observations meet minimum provider confidence (>= 0.50).
- Missing OSM attributes (e.g. lanes, maxspeed) are returned as None and never invented.
- Historical project datasets (BMD-45, extracted_frames, sample videos) do not carry
  GPS coordinates for arbitrary map locations and are reported strictly as general
  project samples, never as location-specific measurements.
- Signal timing recommendations remain `no_recommendation` because one nearest-road
  segment does not supply opposing approach-level traffic demand.
"""

from __future__ import annotations

import csv
import json
import math
import os
import threading
import time
from collections import OrderedDict, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple
from zoneinfo import ZoneInfo

import requests
from dotenv import load_dotenv

from src.signal_control.adaptive_signal import MAX_GREEN, MIN_GREEN, YELLOW_TIME

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV_PATH = PROJECT_ROOT / ".env"
RESULTS_DIR = PROJECT_ROOT / "results"

OVERPASS_ENDPOINTS: Tuple[str, ...] = (
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
)

TOMTOM_FLOW_ENDPOINT = "https://api.tomtom.com/traffic/services/4/flowSegmentData/absolute/10/json"
TOMTOM_PROVIDER_NAME = "TomTom Traffic Flow API"
DEFAULT_TOMTOM_TIMEOUT_S = 8.0
DEFAULT_MIN_TOMTOM_CONFIDENCE = 0.50
MAX_PLAUSIBLE_SPEED_KMH = 300.0

DEFAULT_OVERPASS_TIMEOUT_S = 6.0
DEFAULT_RADIUS_M = 250
DEFAULT_CACHE_TTL_S = 300.0
DEFAULT_CACHE_MAX_SIZE = 256

INDIA_TZ = ZoneInfo("Asia/Kolkata")
INDIA_LAT_MIN = 6.0
INDIA_LAT_MAX = 37.5
INDIA_LNG_MIN = 68.0
INDIA_LNG_MAX = 97.5

# Ordering weight for sorting road segments & identifying dominant OSM highway class.
# Represents roadway hierarchy/classification only, NOT measured traffic volume.
VEHICULAR_HIGHWAY_ORDER: Dict[str, int] = {
    "motorway": 34,
    "motorway_link": 30,
    "trunk": 32,
    "trunk_link": 28,
    "primary": 28,
    "primary_link": 24,
    "secondary": 22,
    "secondary_link": 19,
    "tertiary": 16,
    "tertiary_link": 14,
    "unclassified": 11,
    "residential": 10,
    "living_street": 7,
    "service": 6,
    "road": 10,
}

NON_VEHICULAR_HIGHWAYS = {
    "footway",
    "cycleway",
    "path",
    "pedestrian",
    "steps",
    "bridleway",
    "corridor",
}


class _TTLCache:
    """Thread-safe bounded TTL cache for successful Overpass road-network lookups."""

    def __init__(self, ttl_seconds: float = DEFAULT_CACHE_TTL_S, max_size: int = DEFAULT_CACHE_MAX_SIZE) -> None:
        self.ttl_seconds = ttl_seconds
        self.max_size = max_size
        self._lock = threading.Lock()
        self._store: OrderedDict[Tuple[float, float, int], Tuple[float, Dict[str, Any]]] = OrderedDict()

    def get(self, key: Tuple[float, float, int], now: Optional[float] = None) -> Optional[Dict[str, Any]]:
        ts = time.monotonic() if now is None else now
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            expires_at, value = entry
            if ts >= expires_at:
                del self._store[key]
                return None
            self._store.move_to_end(key)
            return value

    def set(self, key: Tuple[float, float, int], value: Dict[str, Any], now: Optional[float] = None) -> None:
        ts = time.monotonic() if now is None else now
        with self._lock:
            self._store[key] = (ts + self.ttl_seconds, value)
            self._store.move_to_end(key)
            while len(self._store) > self.max_size:
                self._store.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()


_ROAD_CACHE = _TTLCache()


def clear_road_network_cache() -> None:
    """Clear the cached OSM road-network entries (useful in tests)."""
    _ROAD_CACHE.clear()


def get_tomtom_api_key(env_path: Path = ENV_PATH) -> Optional[str]:
    """Load project-root .env if present and read TOMTOM_API_KEY safely."""
    if env_path.is_file():
        load_dotenv(dotenv_path=env_path, override=False)
    raw = os.getenv("TOMTOM_API_KEY")
    if not isinstance(raw, str):
        return None
    cleaned = raw.strip()
    return cleaned if cleaned else None


def _parse_finite_float(
    value: Any,
    *,
    min_val: float = 0.0,
    max_val: Optional[float] = None,
    strictly_positive: bool = False,
) -> Optional[float]:
    if value is None or isinstance(value, bool):
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(num):
        return None
    if strictly_positive and num <= 0.0:
        return None
    if not strictly_positive and num < min_val:
        return None
    if max_val is not None and num > max_val:
        return None
    return num


def _parse_tomtom_coordinates(raw_coords: Any) -> List[Dict[str, float]]:
    if not isinstance(raw_coords, dict):
        return []
    points = raw_coords.get("coordinate")
    if not isinstance(points, list):
        return []
    parsed: List[Dict[str, float]] = []
    for pt in points:
        if not isinstance(pt, dict):
            continue
        lat = _parse_finite_float(pt.get("latitude"), min_val=-90.0, max_val=90.0)
        lng = _parse_finite_float(pt.get("longitude"), min_val=-180.0, max_val=180.0)
        if lat is not None and lng is not None:
            parsed.append({"latitude": lat, "longitude": lng})
    return parsed


def parse_tomtom_flow_response(payload: Any) -> Dict[str, Any]:
    """Validate and extract real TomTom flowSegmentData fields without inventing missing values."""
    if not isinstance(payload, dict) or not isinstance(payload.get("flowSegmentData"), dict):
        raise ValueError("Malformed TomTom response: missing 'flowSegmentData' object.")

    seg = payload["flowSegmentData"]

    raw_closure = seg.get("roadClosure", False)
    if not isinstance(raw_closure, bool):
        raise ValueError("Malformed TomTom response: 'roadClosure' must be boolean.")

    current_speed = _parse_finite_float(
        seg.get("currentSpeed"),
        min_val=0.0,
        max_val=MAX_PLAUSIBLE_SPEED_KMH,
    )
    free_flow_speed = _parse_finite_float(
        seg.get("freeFlowSpeed"),
        min_val=0.0,
        max_val=MAX_PLAUSIBLE_SPEED_KMH,
    )
    current_travel_time = _parse_finite_float(seg.get("currentTravelTime"), min_val=0.0)
    free_flow_travel_time = _parse_finite_float(seg.get("freeFlowTravelTime"), min_val=0.0)
    confidence = _parse_finite_float(seg.get("confidence"), min_val=0.0, max_val=1.0)

    frc_raw = seg.get("frc")
    frc = str(frc_raw).strip() if isinstance(frc_raw, str) and frc_raw.strip() else None
    coordinates = _parse_tomtom_coordinates(seg.get("coordinates"))

    return {
        "current_speed_kmh": current_speed,
        "free_flow_speed_kmh": free_flow_speed,
        "current_travel_time_s": current_travel_time,
        "free_flow_travel_time_s": free_flow_travel_time,
        "confidence": confidence,
        "road_closure": raw_closure,
        "frc": frc,
        "coordinates": coordinates,
    }


def classify_tomtom_congestion(
    parsed_obs: Dict[str, Any],
    min_confidence: float = DEFAULT_MIN_TOMTOM_CONFIDENCE,
) -> Dict[str, Any]:
    """Compute speed_ratio, provisional level, and 0-100 speed-reduction score.

    Formula:
        speed_ratio = currentSpeed / freeFlowSpeed
        congestion_score = round((1 - min(speed_ratio, 1.0)) * 100)
        (Confirmed roadClosure with sufficient confidence => SEVERE, score = 100)

    Provisional project thresholds (not official TomTom classifications):
        LOW:      speed_ratio >= 0.80
        MODERATE: 0.60 <= speed_ratio < 0.80
        HIGH:     0.30 <= speed_ratio < 0.60
        SEVERE:   speed_ratio < 0.30 or confirmed roadClosure
    """
    confidence = parsed_obs.get("confidence")
    road_closure = bool(parsed_obs.get("road_closure", False))
    current_speed = parsed_obs.get("current_speed_kmh")
    free_flow_speed = parsed_obs.get("free_flow_speed_kmh")

    if confidence is None:
        return {
            "status": "insufficient_data",
            "reason": "TomTom observation did not include a valid confidence value.",
            "speed_ratio": None,
            "congestion_level": None,
            "congestion_score": None,
        }

    if confidence < min_confidence:
        return {
            "status": "insufficient_data",
            "reason": (
                f"TomTom provider confidence ({confidence:.2f}) is below minimum required "
                f"threshold ({min_confidence:.2f})."
            ),
            "speed_ratio": None,
            "congestion_level": None,
            "congestion_score": None,
        }

    if current_speed is None or free_flow_speed is None:
        return {
            "status": "insufficient_data",
            "reason": "TomTom observation is missing valid currentSpeed or freeFlowSpeed.",
            "speed_ratio": None,
            "congestion_level": None,
            "congestion_score": None,
        }

    if free_flow_speed <= 0.0:
        return {
            "status": "insufficient_data",
            "reason": "TomTom observation reported zero freeFlowSpeed; speed_ratio cannot be computed.",
            "speed_ratio": None,
            "congestion_level": None,
            "congestion_score": None,
        }

    speed_ratio = round(current_speed / free_flow_speed, 4)

    if road_closure:
        return {
            "status": "available",
            "reason": None,
            "speed_ratio": speed_ratio,
            "congestion_level": "SEVERE",
            "congestion_score": 100,
        }

    clamped_ratio = min(max(speed_ratio, 0.0), 1.0)
    score = int(round((1.0 - clamped_ratio) * 100.0))

    if speed_ratio >= 0.80:
        level = "LOW"
    elif speed_ratio >= 0.60:
        level = "MODERATE"
    elif speed_ratio >= 0.30:
        level = "HIGH"
    else:
        level = "SEVERE"

    return {
        "status": "available",
        "reason": None,
        "speed_ratio": speed_ratio,
        "congestion_level": level,
        "congestion_score": score,
    }


def fetch_tomtom_traffic(
    latitude: float,
    longitude: float,
    api_key: Optional[str] = None,
    timeout_s: float = DEFAULT_TOMTOM_TIMEOUT_S,
    min_confidence: float = DEFAULT_MIN_TOMTOM_CONFIDENCE,
    http_get: Optional[Callable[..., Any]] = None,
    utc_now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Query TomTom flowSegmentData safely without exposing or logging the API key."""
    observed_at = (utc_now or datetime.now(timezone.utc)).isoformat()
    resolved_key = api_key if (isinstance(api_key, str) and api_key.strip()) else get_tomtom_api_key()

    def _unavailable(
        status: str,
        note: str,
        error: Optional[str] = None,
        parsed: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        p = parsed or {}
        return {
            "available": False,
            "status": status,
            "provider": TOMTOM_PROVIDER_NAME,
            "observed_at": observed_at,
            "current_speed_kmh": p.get("current_speed_kmh"),
            "free_flow_speed_kmh": p.get("free_flow_speed_kmh"),
            "speed_ratio": None,
            "current_travel_time_s": p.get("current_travel_time_s"),
            "free_flow_travel_time_s": p.get("free_flow_travel_time_s"),
            "confidence": p.get("confidence"),
            "min_confidence_required": min_confidence,
            "road_closure": p.get("road_closure"),
            "frc": p.get("frc"),
            "coordinates": p.get("coordinates") or [],
            "congestion_level": None,
            "congestion_score": None,
            "error": error,
            "scope_note": (
                "Single-coordinate query targets the nearest road segment only; "
                "does not measure all nearby roads or junction approaches."
            ),
            "note": note,
        }

    if not resolved_key:
        return _unavailable(
            "unavailable",
            "Live traffic unavailable: TOMTOM_API_KEY is not configured in project .env.",
            error="TOMTOM_API_KEY is missing.",
        )

    get_fn = http_get or requests.get
    params = {
        "point": f"{float(latitude):.6f},{float(longitude):.6f}",
        "key": resolved_key,
    }

    try:
        resp = get_fn(
            TOMTOM_FLOW_ENDPOINT,
            params=params,
            headers={"Accept": "application/json"},
            timeout=timeout_s,
        )
    except (requests.Timeout, TimeoutError):
        return _unavailable(
            "timeout",
            "Live traffic unavailable: TomTom Traffic API request timed out.",
            error="TomTom Traffic API request timed out.",
        )
    except Exception as exc:
        # Never embed exception string directly in case it echoes the query string containing `key`.
        return _unavailable(
            "unavailable",
            "Live traffic unavailable: failed to connect to TomTom Traffic API.",
            error=f"TomTom Traffic API request failed ({type(exc).__name__}).",
        )

    status_code = getattr(resp, "status_code", None)
    if status_code == 403:
        return _unavailable(
            "unauthorized",
            "Live traffic unavailable: TomTom API denied access (HTTP 403).",
            error="TomTom API returned HTTP 403 (check API key permissions).",
        )
    if status_code == 429:
        return _unavailable(
            "rate_limited",
            "Live traffic unavailable: TomTom API rate limit exceeded (HTTP 429).",
            error="TomTom API returned HTTP 429 (rate limit exceeded).",
        )
    if status_code != 200:
        return _unavailable(
            "unavailable",
            f"Live traffic unavailable: TomTom API returned HTTP {status_code}.",
            error=f"TomTom API returned HTTP {status_code}.",
        )

    try:
        payload = resp.json()
        parsed = parse_tomtom_flow_response(payload)
    except Exception as exc:
        return _unavailable(
            "malformed",
            "Live traffic unavailable: TomTom API returned malformed data.",
            error=f"Malformed TomTom response ({type(exc).__name__}): {exc}",
        )

    classification = classify_tomtom_congestion(parsed, min_confidence=min_confidence)
    if classification["status"] != "available":
        return _unavailable(
            "insufficient_data",
            f"Live traffic insufficient: {classification['reason']}",
            error=classification["reason"],
            parsed=parsed,
        )

    return {
        "available": True,
        "status": "available",
        "provider": TOMTOM_PROVIDER_NAME,
        "observed_at": observed_at,
        "current_speed_kmh": parsed["current_speed_kmh"],
        "free_flow_speed_kmh": parsed["free_flow_speed_kmh"],
        "speed_ratio": classification["speed_ratio"],
        "current_travel_time_s": parsed["current_travel_time_s"],
        "free_flow_travel_time_s": parsed["free_flow_travel_time_s"],
        "confidence": parsed["confidence"],
        "min_confidence_required": min_confidence,
        "road_closure": parsed["road_closure"],
        "frc": parsed["frc"],
        "coordinates": parsed["coordinates"],
        "congestion_level": classification["congestion_level"],
        "congestion_score": classification["congestion_score"],
        "error": None,
        "scope_note": (
            "Observed for the nearest road segment at the selected coordinate only; "
            "does not measure all nearby roads or intersecting junction approaches."
        ),
        "note": "Live nearest-segment traffic flow observation retrieved from TomTom Traffic Flow API.",
    }


def _parse_positive_int(raw_value: Any) -> Optional[int]:
    """Parse an explicit integer lane count only when unambiguously valid."""
    if raw_value is None or isinstance(raw_value, bool):
        return None
    if isinstance(raw_value, int):
        return raw_value if 1 <= raw_value <= 20 else None
    text = str(raw_value).strip()
    if text.isdigit():
        val = int(text)
        return val if 1 <= val <= 20 else None
    return None


def _build_overpass_query(latitude: float, longitude: float, radius_m: int) -> str:
    return (
        f"[out:json][timeout:10];"
        f"(way[highway](around:{radius_m},{latitude:.6f},{longitude:.6f});"
        f"node[highway=traffic_signals](around:{radius_m},{latitude:.6f},{longitude:.6f}););"
        f"out body;"
    )


def parse_overpass_road_network(payload: Any) -> Dict[str, Any]:
    """Extract only verifiable road, lane, and junction fields from an Overpass payload."""
    if not isinstance(payload, dict) or not isinstance(payload.get("elements"), list):
        raise ValueError("Malformed Overpass response: expected JSON object with 'elements' list.")

    elements = payload["elements"]
    vehicular_roads: List[Dict[str, Any]] = []
    non_vehicular_count = 0
    road_classifications: Dict[str, int] = defaultdict(int)
    road_names_set = set()
    known_lanes: List[int] = []
    maxspeed_known_count = 0
    tagged_junctions = 0
    traffic_signal_nodes = 0
    node_to_way_ids: Dict[int, set] = defaultdict(set)

    for elem in elements:
        if not isinstance(elem, dict):
            continue
        elem_type = elem.get("type")
        tags = elem.get("tags")
        if not isinstance(tags, dict):
            tags = {}

        if elem_type == "node":
            if tags.get("highway") == "traffic_signals":
                traffic_signal_nodes += 1
            continue

        if elem_type != "way":
            continue

        highway = tags.get("highway")
        if not isinstance(highway, str) or not highway.strip():
            continue
        highway = highway.strip()

        if highway in NON_VEHICULAR_HIGHWAYS:
            non_vehicular_count += 1
            continue

        if highway not in VEHICULAR_HIGHWAY_ORDER:
            continue

        way_id = elem.get("id")
        nodes = elem.get("nodes")
        if isinstance(nodes, list) and way_id is not None:
            for nid in nodes:
                if isinstance(nid, int):
                    node_to_way_ids[nid].add(way_id)

        name_raw = tags.get("name")
        name = str(name_raw).strip() if isinstance(name_raw, str) and name_raw.strip() else None
        if name:
            road_names_set.add(name)

        lanes = _parse_positive_int(tags.get("lanes"))
        if lanes is not None:
            known_lanes.append(lanes)

        maxspeed_raw = tags.get("maxspeed")
        maxspeed = (
            str(maxspeed_raw).strip()
            if isinstance(maxspeed_raw, (str, int)) and str(maxspeed_raw).strip()
            else None
        )
        if maxspeed is not None:
            maxspeed_known_count += 1

        oneway_raw = tags.get("oneway")
        oneway = (
            str(oneway_raw).strip()
            if isinstance(oneway_raw, str) and oneway_raw.strip()
            else None
        )

        junction_raw = tags.get("junction")
        junction = (
            str(junction_raw).strip()
            if isinstance(junction_raw, str) and junction_raw.strip()
            else None
        )
        if junction is not None:
            tagged_junctions += 1

        road_classifications[highway] += 1
        vehicular_roads.append(
            {
                "osm_id": way_id,
                "name": name,
                "highway": highway,
                "lanes": lanes,
                "maxspeed": maxspeed,
                "oneway": oneway,
                "junction": junction,
            }
        )

    vehicular_roads.sort(
        key=lambda r: (
            -VEHICULAR_HIGHWAY_ORDER.get(r["highway"], 0),
            0 if r["name"] else 1,
            str(r["name"] or ""),
        )
    )

    shared_node_intersections = sum(1 for way_ids in node_to_way_ids.values() if len(way_ids) >= 2)
    roads_with_lanes = len(known_lanes)
    total_roads = len(vehicular_roads)

    return {
        "status": "ok" if total_roads > 0 else "empty",
        "vehicular_road_count": total_roads,
        "non_vehicular_path_count": non_vehicular_count,
        "road_segments": vehicular_roads[:30],
        "road_classifications": dict(
            sorted(
                road_classifications.items(),
                key=lambda kv: (-VEHICULAR_HIGHWAY_ORDER.get(kv[0], 0), -kv[1], kv[0]),
            )
        ),
        "road_names": sorted(road_names_set)[:25],
        "lane_info": {
            "roads_with_lanes": roads_with_lanes,
            "roads_missing_lanes": total_roads - roads_with_lanes,
            "average_known_lanes": round(sum(known_lanes) / roads_with_lanes, 2)
            if roads_with_lanes > 0
            else None,
            "min_known_lanes": min(known_lanes) if roads_with_lanes > 0 else None,
            "max_known_lanes": max(known_lanes) if roads_with_lanes > 0 else None,
            "note": "Only explicitly tagged OSM 'lanes' values are included; missing values are never assumed.",
        },
        "maxspeed_known_count": maxspeed_known_count,
        "junction_info": {
            "traffic_signal_nodes": traffic_signal_nodes,
            "tagged_junctions": tagged_junctions,
            "shared_node_intersections": shared_node_intersections,
        },
    }


def fetch_osm_road_network(
    latitude: float,
    longitude: float,
    radius_m: int = DEFAULT_RADIUS_M,
    timeout_s: float = DEFAULT_OVERPASS_TIMEOUT_S,
    endpoints: Sequence[str] = OVERPASS_ENDPOINTS,
    http_post: Optional[Callable[..., Any]] = None,
    use_cache: bool = True,
) -> Dict[str, Any]:
    """Query OpenStreetMap Overpass API safely with caching and failure isolation."""
    cache_key = (round(float(latitude), 4), round(float(longitude), 4), int(radius_m))
    if use_cache:
        cached = _ROAD_CACHE.get(cache_key)
        if cached is not None:
            result = dict(cached)
            result["cache"] = {"hit": True, "ttl_seconds": _ROAD_CACHE.ttl_seconds}
            return result

    post_fn = http_post or requests.post
    query = _build_overpass_query(latitude, longitude, radius_m)
    headers = {
        "User-Agent": "AI-Traffic-Flow-Optimization/1.0",
        "Accept": "application/json",
    }

    last_error_status = "unavailable"
    last_error_detail = "Overpass API unavailable."
    saw_timeout = False
    saw_malformed = False

    for endpoint in endpoints:
        try:
            resp = post_fn(endpoint, data={"data": query}, headers=headers, timeout=timeout_s)
        except (requests.Timeout, TimeoutError) as exc:
            saw_timeout = True
            last_error_detail = f"Overpass API request timed out: {exc}"
            continue
        except Exception as exc:
            last_error_status = "unavailable"
            last_error_detail = f"Overpass API connection failed: {exc}"
            continue

        status_code = getattr(resp, "status_code", None)
        if status_code != 200:
            last_error_status = "unavailable"
            last_error_detail = f"Overpass API returned HTTP {status_code}."
            continue

        try:
            payload = resp.json()
            parsed = parse_overpass_road_network(payload)
        except Exception as exc:
            saw_malformed = True
            last_error_detail = f"Malformed Overpass response: {exc}"
            continue

        parsed["source"] = "OpenStreetMap Overpass API"
        parsed["endpoint_used"] = endpoint
        parsed["radius_m"] = radius_m
        parsed["error"] = None
        if use_cache:
            _ROAD_CACHE.set(cache_key, parsed)
        out = dict(parsed)
        out["cache"] = {"hit": False, "ttl_seconds": _ROAD_CACHE.ttl_seconds}
        return out

    if saw_malformed and not saw_timeout:
        final_status = "malformed"
    elif saw_timeout:
        final_status = "timeout"
    else:
        final_status = last_error_status

    return {
        "status": final_status,
        "source": "OpenStreetMap Overpass API",
        "endpoint_used": None,
        "radius_m": radius_m,
        "vehicular_road_count": 0,
        "non_vehicular_path_count": 0,
        "road_segments": [],
        "road_classifications": {},
        "road_names": [],
        "lane_info": {
            "roads_with_lanes": 0,
            "roads_missing_lanes": 0,
            "average_known_lanes": None,
            "min_known_lanes": None,
            "max_known_lanes": None,
            "note": "Road attributes unavailable because Overpass lookup did not succeed.",
        },
        "maxspeed_known_count": 0,
        "junction_info": {
            "traffic_signal_nodes": 0,
            "tagged_junctions": 0,
            "shared_node_intersections": 0,
        },
        "error": last_error_detail,
        "cache": {"hit": False, "ttl_seconds": _ROAD_CACHE.ttl_seconds},
    }


def get_historical_project_baselines(results_dir: Path = RESULTS_DIR) -> Dict[str, Any]:
    """Read actual project-recorded traffic CSV/JSON samples without fabricating GPS links."""
    traffic_summary_path = results_dir / "traffic_analysis" / "traffic_summary.json"
    traffic_density_path = results_dir / "traffic_analysis" / "traffic_density.csv"
    detections_dir = results_dir / "detections"

    traffic_summary = None
    if traffic_summary_path.is_file():
        try:
            traffic_summary = json.loads(traffic_summary_path.read_text(encoding="utf-8"))
        except Exception:
            traffic_summary = None

    density_row_count = 0
    if traffic_density_path.is_file():
        try:
            with traffic_density_path.open(newline="", encoding="utf-8") as fh:
                density_row_count = sum(1 for _ in csv.DictReader(fh))
        except Exception:
            density_row_count = 0

    yolo_sample_runs: List[Dict[str, Any]] = []
    if detections_dir.is_dir():
        seen_sources = set()
        summary_files = sorted(
            detections_dir.glob("*/summary.json"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for sp in summary_files:
            try:
                data = json.loads(sp.read_text(encoding="utf-8"))
                src = str(data.get("source_video") or "")
                if not src or src in seen_sources:
                    continue
                seen_sources.add(src)
                counts = data.get("counts", {})
                yolo_sample_runs.append(
                    {
                        "job_id": data.get("job_id"),
                        "source_video": src,
                        "total_unique_vehicles": counts.get("total_unique_vehicles"),
                        "avg_vehicles_per_frame": counts.get("avg_vehicles_per_frame"),
                        "peak_vehicles_per_frame": counts.get("peak_vehicles_per_frame"),
                    }
                )
            except Exception:
                continue

    has_general_data = bool(traffic_summary is not None or density_row_count > 0 or yolo_sample_runs)

    return {
        "status": "unavailable_for_location",
        "location_specific_available": False,
        "general_samples_available": has_general_data,
        "provenance": "general_project_samples" if has_general_data else "unavailable",
        "gps_associated": False,
        "note": (
            "No GPS-tagged historical traffic measurements exist for the selected coordinates. "
            "BMD-45, extracted_frames, and sample video outputs do not include GPS metadata "
            "and are shown strictly as unrelated general project samples, not location history."
        ),
        "traffic_analysis_summary": traffic_summary,
        "traffic_density_csv_rows": density_row_count,
        "yolo_sample_baselines": yolo_sample_runs,
    }


def resolve_civil_time(
    latitude: float,
    longitude: float,
    utc_now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Resolve civil clock time using Asia/Kolkata for India and UTC fallback outside India."""
    now_utc = utc_now or datetime.now(timezone.utc)
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)
    else:
        now_utc = now_utc.astimezone(timezone.utc)

    in_india_bounds = (
        INDIA_LAT_MIN <= latitude <= INDIA_LAT_MAX
        and INDIA_LNG_MIN <= longitude <= INDIA_LNG_MAX
    )

    if in_india_bounds:
        local_dt = now_utc.astimezone(INDIA_TZ)
        tz_name = "Asia/Kolkata"
        tz_source = "asia_kolkata_india_bounds"
        note = "Civil clock resolved using Asia/Kolkata (IST, UTC+05:30) for Indian coordinates."
    else:
        local_dt = now_utc
        tz_name = "UTC"
        tz_source = "utc_fallback"
        note = (
            "Coordinates lie outside supported Indian geographic bounds; UTC fallback is used "
            "instead of approximating civil time from longitude."
        )

    local_hour = local_dt.hour + (local_dt.minute / 60.0)
    if (8.0 <= local_hour <= 10.5) or (17.0 <= local_hour <= 20.5):
        time_window = "typical_commute_hours"
    elif (6.5 <= local_hour < 8.0) or (10.5 < local_hour < 17.0):
        time_window = "daytime_hours"
    else:
        time_window = "night_or_early_hours"

    return {
        "local_time_iso": local_dt.isoformat(),
        "timezone": tz_name,
        "utc_offset": local_dt.strftime("%z"),
        "timezone_source": tz_source,
        "local_hour": round(local_hour, 2),
        "time_window": time_window,
        "note": note,
    }


def _build_infrastructure_context(
    road_network: Dict[str, Any],
    temporal_context: Dict[str, Any],
) -> Dict[str, Any]:
    """Summarize verified OSM road infrastructure without synthesizing congestion labels."""
    classifications: Dict[str, int] = road_network.get("road_classifications") or {}
    dominant_highway = (
        max(classifications.keys(), key=lambda k: VEHICULAR_HIGHWAY_ORDER.get(k, 0))
        if classifications
        else None
    )

    return {
        "available": road_network.get("status") == "ok",
        "status": road_network.get("status"),
        "source": road_network.get("source"),
        "vehicular_road_count": int(road_network.get("vehicular_road_count") or 0),
        "dominant_highway": dominant_highway,
        "road_classifications": classifications,
        "road_names": road_network.get("road_names") or [],
        "lane_info": road_network.get("lane_info") or {},
        "junction_info": road_network.get("junction_info") or {},
        "temporal_context": temporal_context,
        "note": (
            "Infrastructure context reflects OpenStreetMap roadway topology, explicit lane tags, "
            "junctions, and civil time only; it is kept separate from TomTom traffic speed measurements."
        ),
    }


def _build_assessment_and_signal(
    live_traffic: Dict[str, Any],
    road_network: Dict[str, Any],
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Build evidence-based assessment from valid TomTom observations or return insufficient_data."""
    # Signal recommendation always requires multi-approach traffic observations.
    signal_recommendation = {
        "available": False,
        "is_estimated": True,
        "status": "no_recommendation",
        "reason": (
            "Approach-level traffic volume observations across intersecting directions are required "
            "to recommend green signal timings; a single nearest-road segment observation is not sufficient."
        ),
        "recommended_green_time_s": None,
        "min_green_s": MIN_GREEN,
        "max_green_s": MAX_GREEN,
        "yellow_time_s": YELLOW_TIME,
    }

    limitations: List[str] = [
        "Historical project datasets (BMD-45, extracted_frames, sample videos) lack GPS associations for arbitrary map coordinates.",
        "OpenStreetMap road classifications, lane tags, and junctions describe infrastructure capacity context only and are not merged into the congestion score.",
    ]

    lane_info = road_network.get("lane_info") or {}
    if road_network.get("status") == "ok" and int(lane_info.get("roads_with_lanes") or 0) == 0:
        limitations.append(
            "Explicit OSM 'lanes' tags were absent on nearby roads; missing lane counts were left null rather than assumed."
        )

    if live_traffic.get("available"):
        limitations.insert(
            0,
            "TomTom flowSegmentData measures only the nearest road segment at the selected coordinate and does not measure all nearby roads or junction approaches.",
        )
        estimated_assessment = {
            "available": True,
            "is_estimated": True,
            "status": "available",
            "congestion_level": live_traffic["congestion_level"],
            "congestion_score": live_traffic["congestion_score"],
            "speed_ratio": live_traffic["speed_ratio"],
            "confidence": live_traffic["confidence"],
            "min_confidence_required": live_traffic["min_confidence_required"],
            "road_closure": live_traffic["road_closure"],
            "observed_at": live_traffic["observed_at"],
            "thresholds": {
                "low": "speed_ratio >= 0.80",
                "moderate": "0.60 <= speed_ratio < 0.80",
                "high": "0.30 <= speed_ratio < 0.60",
                "severe": "speed_ratio < 0.30 or confirmed roadClosure",
                "note": "Provisional project classification thresholds based on speed_ratio = currentSpeed / freeFlowSpeed, not official TomTom classifications.",
            },
            "formula": "congestion_score = round((1 - min(currentSpeed / freeFlowSpeed, 1.0)) * 100); 100 if roadClosure is true.",
            "limitations": limitations,
            "provenance": "TomTom Traffic Flow API (nearest-segment speed observation) + provisional project speed-reduction thresholds",
        }
        return estimated_assessment, signal_recommendation

    reason = (
        live_traffic.get("error")
        or live_traffic.get("note")
        or "No valid live traffic observation or location-specific historical traffic measurement is available."
    )
    limitations.insert(
        0,
        "No valid live traffic observation was available from TomTom Traffic Flow API.",
    )
    estimated_assessment = {
        "available": False,
        "is_estimated": True,
        "status": "insufficient_data",
        "congestion_level": None,
        "congestion_score": None,
        "speed_ratio": None,
        "confidence": "none",
        "reason": reason,
        "limitations": limitations,
        "provenance": "No valid live traffic observation available",
    }
    return estimated_assessment, signal_recommendation


def assess_location_congestion(
    latitude: float,
    longitude: float,
    address: Optional[str] = None,
    radius_m: int = DEFAULT_RADIUS_M,
    http_post: Optional[Callable[..., Any]] = None,
    http_get: Optional[Callable[..., Any]] = None,
    tomtom_api_key: Optional[str] = None,
    min_tomtom_confidence: float = DEFAULT_MIN_TOMTOM_CONFIDENCE,
    use_cache: bool = True,
    results_dir: Path = RESULTS_DIR,
    utc_now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Assess location traffic using TomTom live segment data alongside separate OSM infrastructure context."""
    if not (math.isfinite(latitude) and -90.0 <= latitude <= 90.0):
        raise ValueError(f"latitude must be between -90 and 90; got {latitude}")
    if not (math.isfinite(longitude) and -180.0 <= longitude <= 180.0):
        raise ValueError(f"longitude must be between -180 and 180; got {longitude}")

    road_network = fetch_osm_road_network(
        latitude=latitude,
        longitude=longitude,
        radius_m=radius_m,
        http_post=http_post,
        use_cache=use_cache,
    )
    temporal_context = resolve_civil_time(
        latitude=latitude,
        longitude=longitude,
        utc_now=utc_now,
    )
    infrastructure_context = _build_infrastructure_context(
        road_network=road_network,
        temporal_context=temporal_context,
    )
    live_traffic = fetch_tomtom_traffic(
        latitude=latitude,
        longitude=longitude,
        api_key=tomtom_api_key,
        min_confidence=min_tomtom_confidence,
        http_get=http_get,
        utc_now=utc_now,
    )
    historical_data = get_historical_project_baselines(results_dir=results_dir)
    estimated_assessment, signal_recommendation = _build_assessment_and_signal(
        live_traffic=live_traffic,
        road_network=road_network,
    )

    return {
        "location": {
            "latitude": round(float(latitude), 6),
            "longitude": round(float(longitude), 6),
            "address": address.strip() if isinstance(address, str) and address.strip() else None,
        },
        "assessed_at": (utc_now or datetime.now(timezone.utc)).isoformat(),
        "temporal_context": temporal_context,
        "infrastructure_context": infrastructure_context,
        "road_network": road_network,
        "live_traffic": live_traffic,
        "historical_data": historical_data,
        "estimated_assessment": estimated_assessment,
        "signal_recommendation": signal_recommendation,
    }
