"""Vehicle detection and unique vehicle counting package."""

from .congestion import (
    InvalidDetectionJobIdError,
    MalformedDetectionOutputError,
    assess_detection_congestion,
)
from .detector import (
    DEFAULT_DETECTIONS_DIR,
    DEFAULT_MODEL_PATH,
    DEFAULT_YOLO_CONFIG_DIR,
    VehicleDetector,
    get_model,
    process_video,
    transcode_to_h264,
)
from .tracker import (
    BaseTracker,
    CountingLine,
    Detection,
    IoUCentroidTracker,
    TrackedVehicle,
)

__all__ = [
    "BaseTracker",
    "CountingLine",
    "DEFAULT_DETECTIONS_DIR",
    "DEFAULT_MODEL_PATH",
    "DEFAULT_YOLO_CONFIG_DIR",
    "Detection",
    "InvalidDetectionJobIdError",
    "IoUCentroidTracker",
    "MalformedDetectionOutputError",
    "TrackedVehicle",
    "VehicleDetector",
    "assess_detection_congestion",
    "get_model",
    "process_video",
    "transcode_to_h264",
]
