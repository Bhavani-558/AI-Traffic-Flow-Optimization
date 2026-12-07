"""Focused backend unit and API tests for Traffic Analytics endpoints."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import backend.app as backend_app  # noqa: E402
from src.traffic_analysis import (  # noqa: E402
    CANONICAL_VEHICLE_CLASSES,
    InvalidJobIdError,
    get_detection_job_analytics,
    validate_job_id,
)


class _DummyResponse:
    def __init__(self, status_code: int, payload: dict) -> None:
        self.status_code = status_code
        self._payload = payload

    def json(self) -> dict:
        return self._payload


def _write_minimal_summary(job_dir: Path, job_id: str, total_unique: int = 5) -> None:
    payload = {
        "job_id": job_id,
        "source_video": "sample.mp4",
        "model_path": "models/best.pt",
        "settings": {"frame_stride": 2, "conf": 0.25, "iou": 0.45, "imgsz": 640},
        "video_info": {
            "original_resolution": "1280x720",
            "output_resolution": "1280x720",
            "fps": 25.0,
            "total_frames": 10,
            "processed_frames": 5,
            "duration_s": 0.4,
        },
        "counts": {
            "total_unique_vehicles": total_unique,
            "unique_by_class": {"Sedan": 3, "Bus": 2},
            "all_classes_counts": {
                **{cls_name: 0 for cls_name in CANONICAL_VEHICLE_CLASSES},
                "Sedan": 3,
                "Bus": 2,
            },
            "avg_vehicles_per_frame": 1.6,
            "peak_vehicles_per_frame": 3,
            "peak_frame_index": 4,
            "frames_with_vehicles": 4,
        },
        "processing_time_s": 1.25,
    }
    (job_dir / "summary.json").write_text(json.dumps(payload), encoding="utf-8")


class TrafficAnalyticsAPITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(backend_app.app)

    def test_list_real_detection_jobs(self) -> None:
        resp = self.client.get("/api/traffic-analytics/jobs")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertIn("jobs", body)
        self.assertGreaterEqual(body["total_jobs"], 1)

        job_ids = {item["job_id"] for item in body["jobs"]}
        self.assertIn("verify_night_fix", job_ids)

        night_job = next(item for item in body["jobs"] if item["job_id"] == "verify_night_fix")
        self.assertEqual(night_job["source_video"], "night.mp4")
        self.assertEqual(night_job["total_unique_vehicles"], 2)
        self.assertTrue(night_job["has_counts_csv"])

    def test_real_job_analytics_without_coordinates_returns_insufficient_congestion(self) -> None:
        resp = self.client.get("/api/traffic-analytics/jobs/verify_night_fix")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()

        self.assertEqual(body["job"]["job_id"], "verify_night_fix")
        self.assertEqual(body["job"]["source_video"], "night.mp4")
        self.assertEqual(body["video_metrics"]["metric_scope"], "video_detection_only")
        self.assertEqual(body["video_metrics"]["summary"]["total_unique_vehicles"], 2)

        breakdown = body["video_metrics"]["class_breakdown"]
        self.assertEqual([row["vehicle_class"] for row in breakdown], list(CANONICAL_VEHICLE_CLASSES))
        counts_map = {row["vehicle_class"]: row["count"] for row in breakdown}
        self.assertEqual(counts_map["Bus"], 1)
        self.assertEqual(counts_map["Sedan"], 1)

        series = body["video_metrics"]["time_series"]
        self.assertEqual(len(series), 176)
        self.assertEqual(series[0]["frame_index"], 0)
        self.assertIn("timestamp_s", series[0])
        self.assertIn("frame_vehicle_count", series[0])
        self.assertIn("cumulative_unique_vehicles", series[0])

        cong = body["congestion_assessment"]
        self.assertFalse(cong["available"])
        self.assertEqual(cong["status"], "insufficient_data")
        self.assertIsNone(cong["congestion_level"])
        self.assertIsNone(cong["congestion_score"])
        self.assertEqual(body["data_availability"]["counts_csv"], "available")

    def test_tomtom_congestion_reused_for_available_and_low_confidence(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            job_dir = root / "job_0001"
            job_dir.mkdir()
            _write_minimal_summary(job_dir, "job_0001")

            def fake_high_flow(*args, **kwargs):
                return _DummyResponse(
                    200,
                    {
                        "flowSegmentData": {
                            "currentSpeed": 22,
                            "freeFlowSpeed": 50,
                            "currentTravelTime": 100,
                            "freeFlowTravelTime": 44,
                            "confidence": 0.88,
                            "roadClosure": False,
                        }
                    },
                )

            res_high = get_detection_job_analytics(
                "job_0001",
                detections_dir=root,
                latitude=16.5062,
                longitude=80.6480,
                tomtom_api_key="dummy-key",
                http_get=fake_high_flow,
            )
            cong = res_high["congestion_assessment"]
            self.assertTrue(cong["available"])
            self.assertEqual(cong["status"], "available")
            self.assertEqual(cong["current_speed_kmh"], 22.0)
            self.assertEqual(cong["free_flow_speed_kmh"], 50.0)
            self.assertEqual(cong["speed_ratio"], 0.44)
            self.assertEqual(cong["congestion_score"], 56)
            self.assertEqual(cong["congestion_level"], "HIGH")

            def fake_low_conf(*args, **kwargs):
                return _DummyResponse(
                    200,
                    {
                        "flowSegmentData": {
                            "currentSpeed": 10,
                            "freeFlowSpeed": 50,
                            "confidence": 0.30,
                            "roadClosure": False,
                        }
                    },
                )

            res_low_conf = get_detection_job_analytics(
                "job_0001",
                detections_dir=root,
                latitude=16.5062,
                longitude=80.6480,
                tomtom_api_key="dummy-key",
                http_get=fake_low_conf,
            )
            cong_low = res_low_conf["congestion_assessment"]
            self.assertFalse(cong_low["available"])
            self.assertEqual(cong_low["status"], "insufficient_data")
            self.assertIsNone(cong_low["congestion_level"])
            self.assertIsNone(cong_low["congestion_score"])

    def test_validation_missing_and_malformed_job_files(self) -> None:
        # Direct validator checks
        for bad_id in ["../secret", "..\\bad", "ab", "bad;id", "dir/sub"]:
            with self.assertRaises(InvalidJobIdError):
                validate_job_id(bad_id)

        # HTTP validation checks
        self.assertEqual(
            self.client.get("/api/traffic-analytics/jobs/bad;id").status_code,
            400,
        )
        self.assertEqual(
            self.client.get("/api/traffic-analytics/jobs/nonexistent_job_9999").status_code,
            404,
        )
        self.assertEqual(
            self.client.get("/api/traffic-analytics/jobs/verify_night_fix?latitude=16.5").status_code,
            422,
        )
        self.assertEqual(
            self.client.get("/api/traffic-analytics/jobs/verify_night_fix?latitude=95&longitude=80").status_code,
            422,
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)

            # 1. Malformed summary.json -> 422 and skipped from job list
            bad_summary_dir = root / "bad_json_job"
            bad_summary_dir.mkdir()
            (bad_summary_dir / "summary.json").write_text("{not valid json", encoding="utf-8")

            # 2. Valid summary.json, missing counts.csv -> 200 with missing status
            missing_csv_dir = root / "no_csv_job"
            missing_csv_dir.mkdir()
            _write_minimal_summary(missing_csv_dir, "no_csv_job", total_unique=7)

            # 3. Valid summary.json, partially malformed counts.csv -> 200 with partial status
            partial_csv_dir = root / "partial_csv_job"
            partial_csv_dir.mkdir()
            _write_minimal_summary(partial_csv_dir, "partial_csv_job", total_unique=4)
            (partial_csv_dir / "counts.csv").write_text(
                "frame_index,timestamp_s,raw_detections,frame_vehicle_count,cumulative_unique_vehicles\n"
                "0,0.0,1,1,1\n"
                "corrupt_row,abc,bad,not_int,1\n"
                "2,0.08,2,2,3\n",
                encoding="utf-8",
            )

            with patch.object(backend_app, "job_outputs_dir", root):
                listing = self.client.get("/api/traffic-analytics/jobs")
                self.assertEqual(listing.status_code, 200)
                list_data = listing.json()
                self.assertEqual(
                    {j["job_id"] for j in list_data["jobs"]},
                    {"no_csv_job", "partial_csv_job"},
                )
                self.assertEqual(len(list_data["skipped_invalid_jobs"]), 1)

                r_bad = self.client.get("/api/traffic-analytics/jobs/bad_json_job")
                self.assertEqual(r_bad.status_code, 422)

                r_no_csv = self.client.get("/api/traffic-analytics/jobs/no_csv_job")
                self.assertEqual(r_no_csv.status_code, 200)
                d_no_csv = r_no_csv.json()
                self.assertEqual(d_no_csv["data_availability"]["counts_csv"], "missing")
                self.assertEqual(d_no_csv["video_metrics"]["time_series"], [])

                r_partial = self.client.get("/api/traffic-analytics/jobs/partial_csv_job")
                self.assertEqual(r_partial.status_code, 200)
                d_partial = r_partial.json()
                self.assertEqual(d_partial["data_availability"]["counts_csv"], "partial")
                self.assertEqual(d_partial["data_availability"]["counts_csv_valid_rows"], 2)
                self.assertEqual(d_partial["data_availability"]["counts_csv_skipped_rows"], 1)
                self.assertEqual(len(d_partial["video_metrics"]["time_series"]), 2)

    def test_existing_detection_and_legacy_traffic_endpoints_preserved(self) -> None:
        self.assertEqual(self.client.get("/api/traffic").status_code, 200)
        self.assertEqual(
            self.client.get("/api/vehicle-detection/status/verify_night_fix").status_code,
            200,
        )


if __name__ == "__main__":
    unittest.main()
