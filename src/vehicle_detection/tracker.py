"""Modular pure-NumPy/OpenCV multi-object vehicle tracker and optional counting line."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Set, Tuple
import math
import numpy as np


@dataclass
class Detection:
    """Single-frame vehicle detection."""

    bbox: Tuple[float, float, float, float]  # (x1, y1, x2, y2)
    confidence: float
    class_id: int
    class_name: str = ""


@dataclass
class TrackedVehicle:
    """Persistent tracked vehicle state across processed frames."""

    track_id: int
    bbox: Tuple[float, float, float, float]
    centroid: Tuple[float, float]
    prev_centroid: Tuple[float, float]
    class_id: int
    class_name: str
    confidence: float
    hits: int = 1
    age: int = 1
    time_since_update: int = 0
    confirmed: bool = False
    _class_scores: Dict[int, float] = field(default_factory=lambda: defaultdict(float))

    def __post_init__(self) -> None:
        self._class_scores[self.class_id] += max(self.confidence, 0.01)

    def update(self, det: Detection, class_names: Dict[int, str], min_hits: int) -> None:
        """Update track geometry and class voting from a matched detection."""
        self.prev_centroid = self.centroid
        self.bbox = det.bbox
        self.centroid = _bbox_centroid(det.bbox)
        self.confidence = det.confidence
        self.hits += 1
        self.time_since_update = 0

        self._class_scores[det.class_id] += max(det.confidence, 0.01)
        best_cls = max(self._class_scores.items(), key=lambda kv: kv[1])[0]
        self.class_id = best_cls
        self.class_name = class_names.get(best_cls, det.class_name or str(best_cls))

        if self.hits >= min_hits:
            self.confirmed = True


def _bbox_centroid(bbox: Sequence[float]) -> Tuple[float, float]:
    x1, y1, x2, y2 = bbox
    return ((x1 + x2) * 0.5, (y1 + y2) * 0.5)


def compute_iou_matrix(boxes_a: np.ndarray, boxes_b: np.ndarray) -> np.ndarray:
    """Compute pairwise IoU matrix of shape (len(boxes_a), len(boxes_b))."""
    if len(boxes_a) == 0 or len(boxes_b) == 0:
        return np.zeros((len(boxes_a), len(boxes_b)), dtype=np.float32)

    a = boxes_a[:, None, :]  # (N, 1, 4)
    b = boxes_b[None, :, :]  # (1, M, 4)

    inter_x1 = np.maximum(a[..., 0], b[..., 0])
    inter_y1 = np.maximum(a[..., 1], b[..., 1])
    inter_x2 = np.minimum(a[..., 2], b[..., 2])
    inter_y2 = np.minimum(a[..., 3], b[..., 3])

    inter_w = np.maximum(0.0, inter_x2 - inter_x1)
    inter_h = np.maximum(0.0, inter_y2 - inter_y1)
    inter_area = inter_w * inter_h

    area_a = np.maximum(0.0, a[..., 2] - a[..., 0]) * np.maximum(0.0, a[..., 3] - a[..., 1])
    area_b = np.maximum(0.0, b[..., 2] - b[..., 0]) * np.maximum(0.0, b[..., 3] - b[..., 1])
    union = area_a + area_b - inter_area

    return np.where(union > 0.0, inter_area / union, 0.0).astype(np.float32)


def compute_centroid_distances(boxes_a: np.ndarray, boxes_b: np.ndarray) -> np.ndarray:
    """Compute pairwise Euclidean centroid distances of shape (N, M)."""
    if len(boxes_a) == 0 or len(boxes_b) == 0:
        return np.zeros((len(boxes_a), len(boxes_b)), dtype=np.float32)

    cent_a = np.stack([(boxes_a[:, 0] + boxes_a[:, 2]) * 0.5, (boxes_a[:, 1] + boxes_a[:, 3]) * 0.5], axis=1)
    cent_b = np.stack([(boxes_b[:, 0] + boxes_b[:, 2]) * 0.5, (boxes_b[:, 1] + boxes_b[:, 3]) * 0.5], axis=1)
    diff = cent_a[:, None, :] - cent_b[None, :, :]
    return np.linalg.norm(diff, axis=2).astype(np.float32)


class BaseTracker(ABC):
    """Abstract base class so trackers can be swapped cleanly in the future."""

    @abstractmethod
    def update(
        self,
        detections: List[Detection],
        frame_shape: Tuple[int, int],
    ) -> List[TrackedVehicle]:
        """Update tracks with detections from the current frame and return active confirmed tracks."""

    @abstractmethod
    def get_unique_counts(self) -> Dict[str, object]:
        """Return total unique vehicle count and per-class breakdown."""


class CountingLine:
    """Modular virtual counting-line helper for future line-crossing counting."""

    def __init__(
        self,
        start_norm: Tuple[float, float] = (0.0, 0.6),
        end_norm: Tuple[float, float] = (1.0, 0.6),
    ) -> None:
        self.start_norm = start_norm
        self.end_norm = end_norm
        self.crossed_ids: Set[int] = set()

    def get_pixel_points(self, frame_shape: Tuple[int, int]) -> Tuple[Tuple[int, int], Tuple[int, int]]:
        h, w = frame_shape[:2]
        p1 = (int(self.start_norm[0] * w), int(self.start_norm[1] * h))
        p2 = (int(self.end_norm[0] * w), int(self.end_norm[1] * h))
        return p1, p2

    @staticmethod
    def _ccw(a: Tuple[float, float], b: Tuple[float, float], c: Tuple[float, float]) -> float:
        return (c[1] - a[1]) * (b[0] - a[0]) - (b[1] - a[1]) * (c[0] - a[0])

    @classmethod
    def _segments_intersect(
        cls,
        p1: Tuple[float, float],
        p2: Tuple[float, float],
        q1: Tuple[float, float],
        q2: Tuple[float, float],
    ) -> bool:
        return (cls._ccw(p1, q1, q2) * cls._ccw(p2, q1, q2) < 0) and (
            cls._ccw(p1, p2, q1) * cls._ccw(p1, p2, q2) < 0
        )

    def check_tracks(self, tracks: Sequence[TrackedVehicle], frame_shape: Tuple[int, int]) -> int:
        """Record any confirmed tracks whose trajectory crossed the virtual line."""
        p1, p2 = self.get_pixel_points(frame_shape)
        newly_crossed = 0
        for track in tracks:
            if not track.confirmed or track.track_id in self.crossed_ids:
                continue
            if track.prev_centroid == track.centroid:
                continue
            if self._segments_intersect(track.prev_centroid, track.centroid, p1, p2):
                self.crossed_ids.add(track.track_id)
                newly_crossed += 1
        return newly_crossed


class IoUCentroidTracker(BaseTracker):
    """Lightweight pure-NumPy IoU + centroid-distance multi-object tracker."""

    def __init__(
        self,
        class_names: Optional[Dict[int, str]] = None,
        iou_threshold: float = 0.25,
        max_centroid_dist_ratio: float = 0.08,
        max_age: int = 8,
        min_hits: int = 2,
        iou_weight: float = 0.65,
        dist_weight: float = 0.35,
        duplicate_iou_threshold: float = 0.90,
    ) -> None:
        self.class_names: Dict[int, str] = class_names or {}
        self.iou_threshold = iou_threshold
        self.max_centroid_dist_ratio = max_centroid_dist_ratio
        self.max_age = max_age
        self.min_hits = min_hits
        self.iou_weight = iou_weight
        self.dist_weight = dist_weight
        self.duplicate_iou_threshold = duplicate_iou_threshold

        self._next_id = 1
        self._tracks: Dict[int, TrackedVehicle] = {}
        self._confirmed_history: Dict[int, Tuple[int, str]] = {}

    def _register(self, det: Detection) -> TrackedVehicle:
        tid = self._next_id
        self._next_id += 1
        cls_name = self.class_names.get(det.class_id, det.class_name or str(det.class_id))
        centroid = _bbox_centroid(det.bbox)
        track = TrackedVehicle(
            track_id=tid,
            bbox=det.bbox,
            centroid=centroid,
            prev_centroid=centroid,
            class_id=det.class_id,
            class_name=cls_name,
            confidence=det.confidence,
            hits=1,
            age=1,
            time_since_update=0,
            confirmed=(self.min_hits <= 1),
        )
        self._tracks[tid] = track
        if track.confirmed:
            self._confirmed_history[tid] = (track.class_id, track.class_name)
        return track

    def update(
        self,
        detections: List[Detection],
        frame_shape: Tuple[int, int],
    ) -> List[TrackedVehicle]:
        h, w = frame_shape[:2]
        frame_diag = math.hypot(w, h) if (w > 0 and h > 0) else 1000.0
        max_centroid_dist = max(self.max_centroid_dist_ratio * frame_diag, 20.0)

        for track in self._tracks.values():
            track.age += 1
            track.time_since_update += 1

        track_ids = list(self._tracks.keys())
        matched_tracks: Set[int] = set()
        matched_dets: Set[int] = set()

        if track_ids and detections:
            track_boxes = np.array([self._tracks[tid].bbox for tid in track_ids], dtype=np.float32)
            det_boxes = np.array([d.bbox for d in detections], dtype=np.float32)

            ious = compute_iou_matrix(track_boxes, det_boxes)
            dists = compute_centroid_distances(track_boxes, det_boxes)

            # Build candidate (cost, track_idx, det_idx) pairs sorted by lowest cost
            candidates: List[Tuple[float, int, int]] = []
            for ti in range(len(track_ids)):
                for di in range(len(detections)):
                    iou_val = float(ious[ti, di])
                    dist_val = float(dists[ti, di])
                    if iou_val >= self.iou_threshold or dist_val <= max_centroid_dist:
                        norm_dist = min(dist_val / max_centroid_dist, 1.0)
                        cost = self.iou_weight * (1.0 - iou_val) + self.dist_weight * norm_dist
                        candidates.append((cost, ti, di))

            candidates.sort(key=lambda item: item[0])

            for _, ti, di in candidates:
                if ti in matched_tracks or di in matched_dets:
                    continue
                matched_tracks.add(ti)
                matched_dets.add(di)
                tid = track_ids[ti]
                track = self._tracks[tid]
                track.update(detections[di], self.class_names, self.min_hits)
                if track.confirmed:
                    self._confirmed_history[tid] = (track.class_id, track.class_name)

        # Register unmatched detections, suppressing substantial duplicates in the same frame
        accepted_boxes: List[Tuple[float, float, float, float]] = [
            detections[di].bbox for di in matched_dets
        ]
        unmatched_indices = sorted(
            (di for di in range(len(detections)) if di not in matched_dets),
            key=lambda di: detections[di].confidence,
            reverse=True,
        )
        for di in unmatched_indices:
            det = detections[di]
            if accepted_boxes:
                det_box = np.array([det.bbox], dtype=np.float32)
                ref_boxes = np.array(accepted_boxes, dtype=np.float32)
                max_overlap = float(compute_iou_matrix(det_box, ref_boxes).max())
                if max_overlap >= self.duplicate_iou_threshold:
                    continue
            self._register(det)
            accepted_boxes.append(det.bbox)

        # Prune stale tracks
        stale_ids = [
            tid for tid, t in self._tracks.items() if t.time_since_update > self.max_age
        ]
        for tid in stale_ids:
            del self._tracks[tid]

        # Return currently active (recently matched) confirmed tracks
        return [
            t for t in self._tracks.values()
            if t.confirmed and t.time_since_update == 0
        ]

    def get_unique_counts(self) -> Dict[str, object]:
        by_class: Dict[str, int] = defaultdict(int)
        for _, cls_name in self._confirmed_history.values():
            by_class[cls_name] += 1
        return {
            "total_unique_vehicles": len(self._confirmed_history),
            "unique_by_class": dict(sorted(by_class.items(), key=lambda kv: (-kv[1], kv[0]))),
        }
