from __future__ import annotations

import os
from dataclasses import dataclass

import numpy as np
import supervision as sv

from Backend.src.court_config import COURT_VERTICES

# Court-keypoint detection model (Roboflow), run LOCALLY via inference.get_model.
# Weights download once; needs ROBOFLOW_API_KEY. From the Roboflow basketball notebook.
COURT_MODEL_ID = "basketball-court-detection-2/14"

# Confidence handed to the model's infer(). Intentionally low so borderline
# keypoints survive to selection, where auto_calibrate applies the real gate
# (its --min-confidence filter in select_calibration_frame).
DETECTION_CONFIDENCE = 0.3

# The model emits an ordered, fixed set of court vertices, index-aligned with the
# roboflow `sports` NBA CourtConfiguration.vertices. The sports frame (x=length,
# y=width) is the transpose of our court_config frame (x=width, y=length); mapping
# each named landmark through that transpose gives the vertex indices below.
# VERIFY EMPIRICALLY (auto_calibrate --debug) before trusting the orientation.
LANDMARK_BY_VERTEX: dict[int, str] = {
    0:  "near_baseline_left",
    5:  "near_baseline_right",
    9:  "near_ft_left",
    11: "near_ft_right",
    15: "left_sideline_half",
    16: "center",
    17: "right_sideline_half",
    21: "far_ft_left",
    23: "far_ft_right",
    27: "far_baseline_left",
    32: "far_baseline_right",
}


@dataclass(frozen=True)
class CourtKeypoint:
    landmark: str
    x: float
    y: float
    confidence: float


_model = None


def _ensure_mps_stream_compat() -> None:
    """Work around a torch-on-Apple-Silicon incompatibility in the local runtime.

    inference_models wraps ONNX preprocessing in `torch.cuda.stream(stream)`,
    which is meant to be a no-op when `stream is None` (the CPU/MPS path, where
    no CUDA stream is created). But torch 2.12's `StreamContext.__init__`
    eagerly resolves the current device index, dispatching to the active
    accelerator (MPS on Apple Silicon) and calling `torch.mps.current_device()`
    — an attribute that torch build does not define, so `torch.cuda.stream(None)`
    raises `AttributeError`. Providing the missing accessor (MPS has a single
    device, index 0) lets `__init__` complete; with a None stream the context
    body still runs nothing. No effect on machines where the attribute exists.
    """
    import torch  # lazy: only imported once we actually load the local model
    if not hasattr(torch.mps, "current_device"):
        torch.mps.current_device = lambda: 0


def _get_model():
    global _model
    if _model is None:
        api_key = os.environ.get("ROBOFLOW_API_KEY")
        if not api_key:
            raise EnvironmentError("ROBOFLOW_API_KEY environment variable is not set")
        from inference import get_model  # lazy: heavy import, only needed at runtime
        _ensure_mps_stream_compat()
        _model = get_model(model_id=COURT_MODEL_ID, api_key=api_key)
    return _model


def _vertices_to_keypoints(xy: np.ndarray, confidence: np.ndarray) -> list[CourtKeypoint]:
    """Map an ordered vertex array + confidences to named CourtKeypoints.

    xy: shape (N, 2) pixel coords; confidence: shape (N,). Only vertex indices in
    LANDMARK_BY_VERTEX and within bounds are emitted. No confidence filtering here.
    """
    keypoints: list[CourtKeypoint] = []
    n = len(xy)
    for idx, landmark in LANDMARK_BY_VERTEX.items():
        if idx >= n:
            continue
        keypoints.append(CourtKeypoint(
            landmark=landmark,
            x=float(xy[idx][0]),
            y=float(xy[idx][1]),
            confidence=float(confidence[idx]),
        ))
    return keypoints


def detect_court_keypoints(frame: np.ndarray) -> list[CourtKeypoint]:
    """Run the local court-keypoint model on one BGR frame -> named CourtKeypoints.

    Returns [] when the model detects nothing (no keypoints / no confidences).
    """
    model = _get_model()
    result = model.infer(frame, confidence=DETECTION_CONFIDENCE)[0]
    key_points = sv.KeyPoints.from_inference(result)
    if key_points.keypoint_confidence is None or len(key_points.xy) == 0:
        return []
    return _vertices_to_keypoints(key_points.xy[0], key_points.keypoint_confidence[0])


@dataclass(frozen=True)
class CourtVertex:
    court_x: float
    court_y: float
    px: float
    py: float
    confidence: float


def _vertices_to_court_vertices(xy: np.ndarray, confidence: np.ndarray) -> list[CourtVertex]:
    """Pair each in-bounds model vertex with its COURT_VERTICES coordinate.

    xy: shape (N, 2) pixel coords; confidence: shape (N,). Emits one CourtVertex
    per vertex index within bounds of both arrays. No confidence filtering here.
    """
    vertices: list[CourtVertex] = []
    n = len(xy)
    for idx, (cx, cy) in enumerate(COURT_VERTICES):
        if idx >= n:
            continue
        vertices.append(CourtVertex(
            court_x=cx,
            court_y=cy,
            px=float(xy[idx][0]),
            py=float(xy[idx][1]),
            confidence=float(confidence[idx]),
        ))
    return vertices


def detect_court_vertices(frame: np.ndarray) -> list[CourtVertex]:
    """Run the local court-keypoint model on one BGR frame -> all court vertices.

    Returns [] when the model detects nothing. Confidence filtering is the
    caller's responsibility (KeypointHomographyEstimator gates on it).
    """
    model = _get_model()
    result = model.infer(frame, confidence=DETECTION_CONFIDENCE)[0]
    key_points = sv.KeyPoints.from_inference(result)
    if key_points.keypoint_confidence is None or len(key_points.xy) == 0:
        return []
    return _vertices_to_court_vertices(key_points.xy[0], key_points.keypoint_confidence[0])
