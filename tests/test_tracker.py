"""Unit tests for IoUCentroidTracker duplicate suppression and tracking lifecycle."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.vehicle_detection.tracker import (  # noqa: E402
    CountingLine,
    Detection,
    IoUCentroidTracker,
)


class IoUCentroidTrackerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.class_names = {2: "SUV", 3: "MUV", 1: "Sedan"}

    def test_overlapping_suv_muv_boxes_produce_one_unique_track(self) -> None:
        tracker = IoUCentroidTracker(
            class_names=self.class_names,
            iou_threshold=0.20,
            max_centroid_dist_ratio=0.10,
            max_age=6,
            min_hits=2,
            duplicate_iou_threshold=0.90,
        )

        # Simulate 5 frames of one moving vehicle emitting both SUV and MUV boxes (IoU > 0.95)
        frames = [
            [
                Detection((100.0, 100.0, 200.0, 200.0), 0.85, 2, "SUV"),
                Detection((101.0, 100.0, 201.0, 200.0), 0.52, 3, "MUV"),
            ],
            [
                Detection((105.0, 110.0, 205.0, 210.0), 0.82, 2, "SUV"),
                Detection((106.0, 110.0, 206.0, 210.0), 0.48, 3, "MUV"),
            ],
            [
                Detection((110.0, 120.0, 210.0, 220.0), 0.88, 2, "SUV"),
                Detection((110.0, 121.0, 210.0, 221.0), 0.61, 3, "MUV"),
            ],
            [
                Detection((115.0, 130.0, 215.0, 230.0), 0.90, 2, "SUV"),
            ],
        ]

        active_counts = []
        for dets in frames:
            active = tracker.update(dets, (720, 1280))
            active_counts.append(len(active))

        counts = tracker.get_unique_counts()
        self.assertEqual(counts["total_unique_vehicles"], 1)
        self.assertEqual(active_counts, [0, 1, 1, 1])

    def test_two_separate_vehicles_with_low_overlap_produce_two_tracks(self) -> None:
        tracker = IoUCentroidTracker(
            class_names=self.class_names,
            iou_threshold=0.20,
            max_centroid_dist_ratio=0.10,
            max_age=6,
            min_hits=2,
            duplicate_iou_threshold=0.90,
        )

        # Two nearby vehicles with slight edge overlap (IoU ~ 0.04 << 0.90)
        frames = [
            [
                Detection((100.0, 100.0, 200.0, 200.0), 0.90, 2, "SUV"),
                Detection((185.0, 100.0, 285.0, 200.0), 0.88, 1, "Sedan"),
            ],
            [
                Detection((102.0, 108.0, 202.0, 208.0), 0.91, 2, "SUV"),
                Detection((188.0, 106.0, 288.0, 206.0), 0.86, 1, "Sedan"),
            ],
            [
                Detection((104.0, 116.0, 204.0, 216.0), 0.89, 2, "SUV"),
                Detection((190.0, 112.0, 290.0, 212.0), 0.87, 1, "Sedan"),
            ],
        ]

        for idx, dets in enumerate(frames):
            active = tracker.update(dets, (720, 1280))
            if idx >= 1:
                self.assertEqual(len(active), 2)

        counts = tracker.get_unique_counts()
        self.assertEqual(counts["total_unique_vehicles"], 2)
        self.assertEqual(counts["unique_by_class"], {"SUV": 1, "Sedan": 1})

    def test_existing_tracking_lifecycle_and_counting_line_intact(self) -> None:
        tracker = IoUCentroidTracker(
            class_names=self.class_names,
            iou_threshold=0.20,
            max_centroid_dist_ratio=0.10,
            max_age=2,
            min_hits=2,
        )
        line = CountingLine(start_norm=(0.0, 0.5), end_norm=(1.0, 0.5))

        # Frame 0: unconfirmed
        r0 = tracker.update([Detection((20.0, 20.0, 60.0, 40.0), 0.9, 1, "Sedan")], (100, 100))
        self.assertEqual(r0, [])

        # Frame 1: confirmed
        r1 = tracker.update([Detection((20.0, 30.0, 60.0, 50.0), 0.9, 1, "Sedan")], (100, 100))
        self.assertEqual(len(r1), 1)
        self.assertEqual(r1[0].track_id, 1)

        # Frame 2: missed detection (kept alive within max_age=2)
        r2 = tracker.update([], (100, 100))
        self.assertEqual(r2, [])

        # Frame 3: reappears and crosses horizontal line at y=50 -> same track ID 1
        r3 = tracker.update([Detection((20.0, 42.0, 60.0, 62.0), 0.9, 1, "Sedan")], (100, 100))
        self.assertEqual(len(r3), 1)
        self.assertEqual(r3[0].track_id, 1)
        self.assertEqual(line.check_tracks(r3, (100, 100)), 1)
        self.assertEqual(tracker.get_unique_counts()["total_unique_vehicles"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
