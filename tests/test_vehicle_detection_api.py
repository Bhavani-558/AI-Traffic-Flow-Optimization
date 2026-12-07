"""Backend API tests for Phase 2 Vehicle Detection & Counting endpoints."""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app import (  # noqa: E402
    _DETECTION_JOBS,
    _JOBS_LOCK,
    _run_detection_job,
    app,
    job_outputs_dir,
    sample_videos_dir,
)
from src.vehicle_detection.detector import (  # noqa: E402
    DEFAULT_MODEL_PATH,
    get_model,
    resolve_model_path,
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
