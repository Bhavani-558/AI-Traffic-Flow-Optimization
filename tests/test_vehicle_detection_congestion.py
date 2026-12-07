"""Focused tests for Video Detection Traffic Congestion Assessment."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import backend.app as backend_app  # noqa: E402
from src.vehicle_detection import (  # noqa: E402
    InvalidDetectionJobIdError,
    assess_detection_congestion,
)


class _DummyResponse:
    def __init__(self, status_code: int, payload: dict) -> None:
        self.status_code = status_code
        self._payload = payload

    def json(self) -> dict:
        return self._payload


def _write_summary(
    job_dir: Path,
    job_id: str,
    *,
    total_unique: int,
    peak: int,
    avg: float,
    frames_with_vehicles: int,
    processed_frames: int,
    duration_s: float = 20.0,
) -> None:
    payload = {
        "job_id": job_id,
        "source_video": "traffic.mp4",
        "settings": {"frame_stride": 2, "conf": 0.25, "iou": 0.45, "imgsz": 640},
        "video_info": {
            "fps": 25.0,
            "total_frames": processed_frames * 2,
            "processed_frames": processed_frames,
            "duration_s": duration_s,
        },
        "counts": {
            "total_unique_vehicles": total_unique,
            "peak_vehicles_per_frame": peak,
            "avg_vehicles_per_frame": avg,
            "frames_with_vehicles": frames_with_vehicles,
            "line_crossed_count": None,
        },
    }
    (job_dir / "summary.json").write_text(json.dumps(payload), encoding="utf-8")


class VehicleDetectionCongestionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(backend_app.app)

    def test_real_job_activity_and_insufficient_congestion_without_location(self) -> None:
        resp = self.client.get("/api/vehicle-detection/congestion/verify_night_fix")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()

        self.assertEqual(body["job_id"], "verify_night_fix")
        self.assertEqual(body["assessment"]["status"], "insufficient_data")
        self.assertIsNone(body["assessment"]["congestion_level"])
        self.assertIsNone(body["assessment"]["congestion_score"])
        self.assertFalse(body["assessment"]["count_only_classification_used"])
        self.assertIn("Insufficient data", body["assessment"]["reason"])

        va = body["video_activity"]
        self.assertEqual(va["metric_scope"], "video_detection_only")
        self.assertEqual(va["total_unique_vehicles"], 2)
        self.assertEqual(va["frames_with_vehicles"], 4)
        self.assertEqual(va["processed_frames"], 176)
        self.assertEqual(va["vehicle_presence_ratio"], round(4 / 176, 4))
        self.assertEqual(va["unique_vehicles_per_minute"], round((2 / 14.0) * 60.0, 2))
        self.assertIsNotNone(va["mean_track_dwell_s"])
        self.assertEqual(va["counts_csv_status"], "available")

        gaps = body["measurement_gaps"]
        self.assertFalse(gaps["physical_speed_kmh"]["available"])
        self.assertFalse(gaps["queue_length_m"]["available"])
        self.assertFalse(gaps["spatial_density_veh_per_km_ln"]["available"])
        self.assertFalse(gaps["line_crossing_count"]["available"])

        tomtom = body["tomtom_road_segment"]
        self.assertFalse(tomtom["available"])
        self.assertEqual(tomtom["status"], "insufficient_data")

    def test_high_vehicle_counts_never_fabricate_congestion_level(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            job_dir = root / "busy_clip"
            job_dir.mkdir()
            _write_summary(
                job_dir,
                "busy_clip",
                total_unique=150,
                peak=35,
                avg=24.0,
                frames_with_vehicles=100,
                processed_frames=100,
                duration_s=30.0,
            )

            no_loc = assess_detection_congestion("busy_clip", detections_dir=root)
            self.assertEqual(no_loc["video_activity"]["vehicle_presence_pct"], 100.0)
            self.assertEqual(no_loc["video_activity"]["unique_vehicles_per_minute"], 300.0)
            self.assertEqual(no_loc["assessment"]["status"], "insufficient_data")
            self.assertIsNone(no_loc["assessment"]["congestion_level"])

            def low_conf_http(*args, **kwargs):
                return _DummyResponse(
                    200,
                    {
                        "flowSegmentData": {
                            "currentSpeed": 12,
                            "freeFlowSpeed": 50,
                            "confidence": 0.25,
                            "roadClosure": False,
                        }
                    },
                )

            low_conf = assess_detection_congestion(
                "busy_clip",
                detections_dir=root,
                latitude=16.5062,
                longitude=80.6480,
                tomtom_api_key="dummy-key",
                http_get=low_conf_http,
            )
            self.assertEqual(low_conf["assessment"]["status"], "insufficient_data")
            self.assertIsNone(low_conf["assessment"]["congestion_level"])
            self.assertIsNone(low_conf["assessment"]["congestion_score"])

    def test_tomtom_congestion_classifications_reused_when_location_valid(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            job_dir = root / "road_clip"
            job_dir.mkdir()
            _write_summary(
                job_dir,
                "road_clip",
                total_unique=8,
                peak=3,
                avg=1.5,
                frames_with_vehicles=40,
                processed_frames=80,
                duration_s=16.0,
            )
            (job_dir / "counts.csv").write_text(
                "frame_index,timestamp_s,raw_detections,frame_vehicle_count,cumulative_unique_vehicles,active_track_ids\n"
                "0,0.0,1,1,1,1\n"
                "2,0.08,2,2,2,1;2\n",
                encoding="utf-8",
            )

            def low_http(*args, **kwargs):
                return _DummyResponse(
                    200,
                    {
                        "flowSegmentData": {
                            "currentSpeed": 45,
                            "freeFlowSpeed": 50,
                            "confidence": 0.92,
                            "roadClosure": False,
                        }
                    },
                )

            res_low = assess_detection_congestion(
                "road_clip",
                detections_dir=root,
                latitude=16.5062,
                longitude=80.6480,
                tomtom_api_key="dummy-key",
                http_get=low_http,
            )
            self.assertEqual(res_low["assessment"]["status"], "available")
            self.assertEqual(res_low["assessment"]["congestion_level"], "LOW")
            self.assertEqual(res_low["assessment"]["congestion_score"], 10)
            self.assertEqual(res_low["tomtom_road_segment"]["current_speed_kmh"], 45.0)
            self.assertEqual(res_low["tomtom_road_segment"]["free_flow_speed_kmh"], 50.0)
            self.assertEqual(res_low["tomtom_road_segment"]["speed_ratio"], 0.9)
            self.assertEqual(res_low["video_activity"]["total_raw_detections"], 3)
            self.assertIsNotNone(res_low["video_activity"]["mean_track_dwell_s"])

            def severe_http(*args, **kwargs):
                return _DummyResponse(
                    200,
                    {
                        "flowSegmentData": {
                            "currentSpeed": 12,
                            "freeFlowSpeed": 50,
                            "confidence": 0.85,
                            "roadClosure": False,
                        }
                    },
                )

            res_severe = assess_detection_congestion(
                "road_clip",
                detections_dir=root,
                latitude=16.5062,
                longitude=80.6480,
                tomtom_api_key="dummy-key",
                http_get=severe_http,
            )
            self.assertEqual(res_severe["assessment"]["status"], "available")
            self.assertEqual(res_severe["assessment"]["congestion_level"], "SEVERE")
            self.assertEqual(res_severe["assessment"]["congestion_score"], 76)

    def test_validation_and_existing_status_endpoint_preserved(self) -> None:
        with self.assertRaises(InvalidDetectionJobIdError):
            assess_detection_congestion("../bad")

        self.assertEqual(
            self.client.get("/api/vehicle-detection/congestion/bad;id").status_code,
            400,
        )
        self.assertEqual(
            self.client.get("/api/vehicle-detection/congestion/does_not_exist_999").status_code,
            404,
        )
        self.assertEqual(
            self.client.get("/api/vehicle-detection/congestion/verify_night_fix?latitude=16.5").status_code,
            422,
        )

        status_resp = self.client.get("/api/vehicle-detection/status/verify_night_fix")
        self.assertEqual(status_resp.status_code, 200)
        status_json = status_resp.json()
        self.assertEqual(status_json["status"], "completed")
        self.assertIn("summary", status_json)
        self.assertEqual(status_json["annotated_video_url"], "/detection_output/verify_night_fix/annotated.mp4")


if __name__ == "__main__":
    unittest.main()
