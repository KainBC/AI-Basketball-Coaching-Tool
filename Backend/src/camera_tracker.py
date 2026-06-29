from __future__ import annotations

import cv2
import numpy as np


class CameraTracker:
    """Tracks camera motion by matching frames to a fixed reference frame.

    track() returns the homography mapping current-frame pixels back to the
    reference frame, or None if the match is too weak to trust.
    """

    def __init__(self, reference_frame_gray: np.ndarray, n_features: int = 2000, min_inliers: int = 30) -> None:
        self._orb = cv2.ORB_create(n_features)
        self._bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
        self._kp_ref, self._des_ref = self._orb.detectAndCompute(reference_frame_gray, None)
        self.min_inliers = min_inliers

    def track(self, frame_gray: np.ndarray) -> "np.ndarray | None":
        if self._des_ref is None:
            return None
        kp, des = self._orb.detectAndCompute(frame_gray, None)
        if des is None or len(kp) < self.min_inliers:
            return None
        matches = self._bf.match(self._des_ref, des)
        if len(matches) < self.min_inliers:
            return None
        matches = sorted(matches, key=lambda m: m.distance)[:200]
        cur = np.float32([kp[m.trainIdx].pt for m in matches]).reshape(-1, 1, 2)
        ref = np.float32([self._kp_ref[m.queryIdx].pt for m in matches]).reshape(-1, 1, 2)
        M, mask = cv2.findHomography(cur, ref, cv2.RANSAC, 5.0)
        if M is None or mask is None or int(mask.sum()) < self.min_inliers:
            return None
        return M
