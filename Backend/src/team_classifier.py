from __future__ import annotations

import cv2
import numpy as np
from sklearn.cluster import KMeans

from Backend.src.tracking import TrackedDetection


_OBSERVATIONS_NEEDED = 3  # crops to average before locking in a colour


class TeamClassifier:
    def __init__(self) -> None:
        self._colours: dict[int, np.ndarray] = {}
        self._teams: dict[int, int] = {}
        self._fitted: bool = False
        self._pending: dict[int, list[np.ndarray]] = {}
        self._centroids: np.ndarray | None = None  # fixed after first KMeans fit

    def observe(
        self,
        tracker_id: int,
        frame: np.ndarray,
        detection: TrackedDetection,
    ) -> None:
        if tracker_id in self._colours:
            return

        h_frame, w_frame = frame.shape[:2]
        x1 = int(detection.x1)
        y1 = int(detection.y1)
        x2 = int(detection.x2)
        y2 = int(detection.y2)
        w = x2 - x1
        h = y2 - y1

        cx1 = max(0, int(x1 + w * 0.1))
        cx2 = min(w_frame, int(x2 - w * 0.1))
        cy1 = max(0, y1)
        cy2 = min(h_frame, int(y1 + h * 0.5))

        if cx2 <= cx1 or cy2 <= cy1:
            return

        crop = frame[cy1:cy2, cx1:cx2]
        crop = cv2.resize(crop, (32, 32))
        pixels = crop.reshape(-1, 3).astype(float)

        km = KMeans(n_clusters=1, n_init=1, random_state=0)
        km.fit(pixels)
        colour = km.cluster_centers_[0]

        self._pending.setdefault(tracker_id, []).append(colour)
        if len(self._pending[tracker_id]) >= _OBSERVATIONS_NEEDED:
            self._colours[tracker_id] = np.mean(self._pending.pop(tracker_id), axis=0)
            self._refit()

    def get_team(self, tracker_id: int) -> int | None:
        return self._teams.get(tracker_id)

    def _refit(self) -> None:
        if len(self._colours) < 2:
            return

        ids = list(self._colours.keys())
        colours = np.array([self._colours[i] for i in ids])
        km = KMeans(n_clusters=2, n_init=10, random_state=0)
        km.fit(colours)

        labels = km.labels_.copy()
        centroids = km.cluster_centers_.copy()

        if self._centroids is not None:
            # Align new cluster labels to previous centroids so team 0/1 never
            # flip as new players are added. If centroid[0] from this fit is
            # closer to the OLD centroid[1], swap all labels.
            d_straight = (np.linalg.norm(centroids[0] - self._centroids[0]) +
                          np.linalg.norm(centroids[1] - self._centroids[1]))
            d_swapped  = (np.linalg.norm(centroids[0] - self._centroids[1]) +
                          np.linalg.norm(centroids[1] - self._centroids[0]))
            if d_swapped < d_straight:
                labels = 1 - labels
                centroids = centroids[[1, 0]]

        for i, label in zip(ids, labels):
            self._teams[i] = int(label)
        self._centroids = centroids
        self._fitted = True
