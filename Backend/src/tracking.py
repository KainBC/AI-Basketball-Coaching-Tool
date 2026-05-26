from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import supervision as sv
from trackers import ByteTrackTracker

from Backend.src.detection import PlayerDetection


@dataclass(frozen=True)
class TrackedDetection:
    x1: float
    y1: float
    x2: float
    y2: float
    confidence: float
    tracker_id: int


class PlayerTracker:
    def __init__(
        self,
        frame_rate: float = 30.0,
        track_activation_threshold: float = 0.25,
        high_conf_det_threshold: float = 0.5,
        lost_track_buffer: int = 30,
        minimum_consecutive_frames: int = 2,
        minimum_iou_threshold: float = 0.1,
    ):
        self._tracker = ByteTrackTracker(
            frame_rate=frame_rate,
            track_activation_threshold=track_activation_threshold,
            high_conf_det_threshold=high_conf_det_threshold,
            lost_track_buffer=lost_track_buffer,
            minimum_consecutive_frames=minimum_consecutive_frames,
            minimum_iou_threshold=minimum_iou_threshold,
        )

    def update(self, detections: list[PlayerDetection]) -> list[TrackedDetection]:
        if not detections:
            self._tracker.update(sv.Detections.empty())
            return []

        xyxy = np.array(
            [[d.x1, d.y1, d.x2, d.y2] for d in detections], dtype=float
        )
        confidence = np.array([d.confidence for d in detections], dtype=float)
        sv_dets = sv.Detections(xyxy=xyxy, confidence=confidence)

        tracked = self._tracker.update(sv_dets)

        return [
            TrackedDetection(
                x1=float(tracked.xyxy[i, 0]),
                y1=float(tracked.xyxy[i, 1]),
                x2=float(tracked.xyxy[i, 2]),
                y2=float(tracked.xyxy[i, 3]),
                confidence=float(tracked.confidence[i]),
                tracker_id=int(tracked.tracker_id[i]),
            )
            for i in range(len(tracked))
            if tracked.tracker_id is not None and tracked.tracker_id[i] != -1
        ]
