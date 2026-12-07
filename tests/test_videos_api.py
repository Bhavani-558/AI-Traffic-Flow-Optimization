"""Focused backend API tests for Video Comparison listing and streaming endpoints."""

from __future__ import annotations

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


class VideoComparisonAPITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(backend_app.app)

    def test_list_videos_returns_api_video_urls(self) -> None:
        resp = self.client.get("/api/videos")
        self.assertEqual(resp.status_code, 200)

        payload = resp.json()
        self.assertIn("videos", payload)
        urls = payload["videos"]
        self.assertIsInstance(urls, list)
        self.assertEqual(
            urls,
            [
                "/api/video/fixed_time_simulation_h264.mp4",
                "/api/video/adaptive_simulation_h264.mp4",
                "/api/video/traffic_optimization_comparison_h264.mp4",
            ],
        )
        for url in urls:
            self.assertTrue(url.startswith("/api/video/"))
            self.assertFalse(url.startswith("/videos/"))

    def test_stream_all_listed_videos_mp4(self) -> None:
        listing = self.client.get("/api/videos")
        self.assertEqual(listing.status_code, 200)

        for url in listing.json()["videos"]:
            filename = url.rsplit("/", 1)[-1]
            disk_file = backend_app.video_dir / filename
            self.assertTrue(disk_file.is_file(), f"Expected video on disk: {disk_file}")

            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, f"Failed streaming {url}")
            self.assertTrue(
                resp.headers.get("content-type", "").startswith("video/mp4"),
                f"Unexpected content-type for {url}: {resp.headers.get('content-type')}",
            )
            self.assertEqual(
                resp.headers.get("content-disposition"),
                f'inline; filename="{filename}"',
            )
            self.assertEqual(len(resp.content), disk_file.stat().st_size)
            self.assertIn(b"ftyp", resp.content[:32])

            range_resp = self.client.get(url, headers={"Range": "bytes=0-1023"})
            self.assertIn(range_resp.status_code, (200, 206))
            if range_resp.status_code == 206:
                self.assertEqual(len(range_resp.content), 1024)

    def test_stream_missing_valid_filename_returns_404(self) -> None:
        resp = self.client.get("/api/video/missing_comparison_h264.mp4")
        self.assertEqual(resp.status_code, 404)
        self.assertEqual(resp.json().get("detail"), "Video not found")

    def test_stream_invalid_filenames_rejected(self) -> None:
        from fastapi import HTTPException

        # Single-segment invalid filenames reach get_video() and return 400
        bad_single_segment_paths = [
            "/api/video/..%5Cfixed_time_simulation_h264.mp4",
            "/api/video/foo..bar.mp4",
            "/api/video/not_a_video.txt",
            "/api/video/.hidden_h264.mp4",
            "/api/video/bad;name.mp4",
            "/api/video/%20%20%20",
        ]
        for path in bad_single_segment_paths:
            resp = self.client.get(path)
            self.assertEqual(
                resp.status_code,
                400,
                f"Expected 400 for invalid filename {path}, got {resp.status_code}: {resp.text}",
            )

        # Encoded slash traversal never reaches the filesystem (404 from router or 400 from validator)
        for traversal_path in [
            "/api/video/..%2F..%2F.env",
            "/api/video/subdir%2Ffixed_time_simulation_h264.mp4",
        ]:
            resp = self.client.get(traversal_path)
            self.assertIn(resp.status_code, (400, 404))

        # Direct helper validation rejects slashes, backslashes, and '..' with 400
        for raw_name in ["../.env", "..\\fixed_time_simulation_h264.mp4", "a/b.mp4", ".."]:
            with self.assertRaises(HTTPException) as ctx:
                backend_app._resolve_demo_video(raw_name)
            self.assertEqual(ctx.exception.status_code, 400)

    def test_list_videos_missing_or_empty_dir_returns_404(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            empty_dir = Path(tmpdir) / "empty_demo"
            empty_dir.mkdir()
            with patch.object(backend_app, "video_dir", empty_dir):
                resp_empty = self.client.get("/api/videos")
                self.assertEqual(resp_empty.status_code, 404)

            missing_dir = Path(tmpdir) / "does_not_exist"
            with patch.object(backend_app, "video_dir", missing_dir):
                resp_missing = self.client.get("/api/videos")
                self.assertEqual(resp_missing.status_code, 404)


if __name__ == "__main__":
    unittest.main()
