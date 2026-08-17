from __future__ import annotations

import cv2
import numpy as np
from sklearn.cluster import KMeans

from Backend.src.tracking import TrackedDetection


_OBSERVATIONS_NEEDED = 3  # crops before a track is eligible for a team

# Jersey sampling window, as fractions of the detection box. Detection boxes are
# loose: the top half of a box is mostly head, court floor and crowd, and a mean
# over it tracks the background rather than the uniform. This narrow band across
# the chest is almost entirely jersey.
_TORSO_X_INSET  = 0.30
_TORSO_Y_TOP    = 0.20
_TORSO_Y_BOTTOM = 0.42

# Within that band, keep only the brightest quartile of pixels. What is left of
# the background (and the shadowed skin at the band's edges) is darker than the
# uniform, so this suppresses it without discarding hue — a dark jersey still
# reads as its own colour, just the lighter pixels of it.
_JERSEY_PERCENTILE = 75

_REFIT_EVERY = 10  # observations between re-clusterings

_LUMA = np.array([0.114, 0.587, 0.299])  # BGR -> perceived brightness


class TeamClassifier:
    def __init__(self) -> None:
        self._sums: dict[int, np.ndarray] = {}
        self._counts: dict[int, int] = {}
        self._teams: dict[int, int] = {}
        self._fitted: bool = False
        self._centroids: np.ndarray | None = None  # previous fit, for label alignment
        self._since_refit: int = 0

    def observe(
        self,
        tracker_id: int,
        frame: np.ndarray,
        detection: TrackedDetection,
    ) -> None:
        crop = self._torso_crop(frame, detection)
        if crop is None:
            return

        colour = self._jersey_colour(crop)
        # Running mean over the track's whole lifetime. Locking a colour after
        # the first few crops freezes in whatever the player looked like during
        # those consecutive frames — mid-occlusion, motion-blurred, or facing
        # away. Accumulating instead lets sustained evidence outvote a bad start.
        if tracker_id in self._sums:
            self._sums[tracker_id] += colour
            self._counts[tracker_id] += 1
        else:
            self._sums[tracker_id] = colour
            self._counts[tracker_id] = 1

        self._since_refit += 1
        just_eligible = self._counts[tracker_id] == _OBSERVATIONS_NEEDED
        if just_eligible or self._since_refit >= _REFIT_EVERY:
            self._refit()

    def get_team(self, tracker_id: int) -> int | None:
        return self._teams.get(tracker_id)

    @staticmethod
    def _torso_crop(frame: np.ndarray, detection: TrackedDetection) -> np.ndarray | None:
        h_frame, w_frame = frame.shape[:2]
        x1, y1 = int(detection.x1), int(detection.y1)
        x2, y2 = int(detection.x2), int(detection.y2)
        w, h = x2 - x1, y2 - y1

        cx1 = max(0, int(x1 + w * _TORSO_X_INSET))
        cx2 = min(w_frame, int(x2 - w * _TORSO_X_INSET))
        cy1 = max(0, int(y1 + h * _TORSO_Y_TOP))
        cy2 = min(h_frame, int(y1 + h * _TORSO_Y_BOTTOM))

        if cx2 <= cx1 or cy2 <= cy1:
            return None
        return frame[cy1:cy2, cx1:cx2]

    @staticmethod
    def _jersey_colour(crop: np.ndarray) -> np.ndarray:
        pixels = cv2.resize(crop, (32, 32)).reshape(-1, 3).astype(float)
        luma = pixels @ _LUMA
        bright = pixels[luma >= np.percentile(luma, _JERSEY_PERCENTILE)]
        # percentile can select nothing only if the crop is empty, which
        # _torso_crop already rules out; fall back to the plain mean regardless.
        return bright.mean(axis=0) if len(bright) else pixels.mean(axis=0)

    def _mean_colours(self) -> tuple[list[int], np.ndarray]:
        ids = [i for i, n in self._counts.items() if n >= _OBSERVATIONS_NEEDED]
        colours = np.array([self._sums[i] / self._counts[i] for i in ids])
        return ids, colours

    def _refit(self) -> None:
        self._since_refit = 0
        ids, colours = self._mean_colours()
        if len(ids) < 2:
            return
        if len(np.unique(colours, axis=0)) < 2:
            # Every eligible track has the same colour so far — there is no
            # split to find, and asking KMeans for two clusters just warns.
            return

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
