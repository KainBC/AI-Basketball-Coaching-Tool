import os
from dataclasses import dataclass
from typing import Optional

import numpy as np
from inference_sdk import InferenceHTTPClient

WORKSPACE = "kains-workspace"
WORKFLOW_ID = "detect-count-and-visualize-3"
API_URL = "https://detect.roboflow.com"

# Name of the output node in the workflow that contains detection predictions.
# Open the workflow in Roboflow and check the output node label if this needs updating.
PREDICTIONS_OUTPUT_KEY = "predictions"


@dataclass(frozen=True)
class PlayerDetection:
    x1: float
    y1: float
    x2: float
    y2: float
    confidence: float


_client: Optional[InferenceHTTPClient] = None


def _get_client() -> InferenceHTTPClient:
    global _client
    if _client is None:
        api_key = os.environ.get("ROBOFLOW_API_KEY")
        if not api_key:
            raise EnvironmentError("ROBOFLOW_API_KEY environment variable is not set")
        _client = InferenceHTTPClient(api_url=API_URL, api_key=api_key)
    return _client


def detect_players(frame: np.ndarray) -> list[PlayerDetection]:
    """
    Run the Roboflow detection workflow on a single BGR frame.

    Returns PlayerDetection objects with pixel-space [x1, y1, x2, y2] corners
    and a confidence score. Only predictions whose class is 'player' are returned;
    the workflow visualization output is excluded from the request to save bandwidth.
    """
    client = _get_client()

    results: list[dict] = client.run_workflow(
        workspace_name=WORKSPACE,
        workflow_id=WORKFLOW_ID,
        images={"image": frame},
        excluded_fields=["visualization"],
    )

    raw_output = results[0].get(PREDICTIONS_OUTPUT_KEY, {})

    # The detection model block returns {"image": {...}, "predictions": [...]}
    # nested under the workflow output node key.
    if isinstance(raw_output, dict):
        raw_preds = raw_output.get("predictions", [])
    else:
        raw_preds = raw_output  # already a flat list in some SDK versions

    detections: list[PlayerDetection] = []
    for pred in raw_preds:
        if pred.get("class", "").lower() != "player":
            continue
        cx, cy = pred["x"], pred["y"]
        w, h = pred["width"], pred["height"]
        detections.append(PlayerDetection(
            x1=cx - w / 2,
            y1=cy - h / 2,
            x2=cx + w / 2,
            y2=cy + h / 2,
            confidence=pred["confidence"],
        ))

    return detections
