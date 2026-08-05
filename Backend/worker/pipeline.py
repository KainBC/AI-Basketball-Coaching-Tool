from __future__ import annotations

from typing import Callable

import cv2
import numpy as np

from Backend.src.detection import detect_players
from Backend.src.tracking import PlayerTracker
from Backend.src.team_classifier import TeamClassifier
from Backend.src.homography import COURT_WIDTH_FT, COURT_LENGTH_FT
from Backend.src.keypoint_homography import KeypointHomographyEstimator

# Court canvas constants (8 px/ft, 20 px padding)
_SCALE = 8
_PAD   = 20
_CW    = int(COURT_WIDTH_FT  * _SCALE) + 2 * _PAD   # 440 px
_CH    = int(COURT_LENGTH_FT * _SCALE) + 2 * _PAD   # 772 px

_TEAM_BGR   = {0: (255, 121, 41), 1: (54, 67, 244)}
_UNKNOWN    = (128, 128, 128)
_COURT_BG   = (140, 180, 210)
_LINE_CLR   = (255, 255, 255)
_FONT       = cv2.FONT_HERSHEY_SIMPLEX

_MARGIN_FT    = 5.0
_MIN_FRAMES   = 15
_OUTSIDE_RATIO = 0.70


def _in_bounds(wx: float, wy: float) -> bool:
    return (
        -_MARGIN_FT <= wx <= COURT_WIDTH_FT + _MARGIN_FT
        and -_MARGIN_FT <= wy <= COURT_LENGTH_FT + _MARGIN_FT
    )


def _px(x_ft: float, y_ft: float) -> tuple[int, int]:
    return int(x_ft * _SCALE) + _PAD, int(y_ft * _SCALE) + _PAD


def _blank_court() -> np.ndarray:
    canvas = np.full((_CH, _CW, 3), _COURT_BG, dtype=np.uint8)
    cv2.rectangle(canvas, _px(0, 0), _px(COURT_WIDTH_FT, COURT_LENGTH_FT), _LINE_CLR, 2)
    cv2.line(canvas, _px(0, COURT_LENGTH_FT / 2), _px(COURT_WIDTH_FT, COURT_LENGTH_FT / 2), _LINE_CLR, 1)
    cv2.circle(canvas, _px(COURT_WIDTH_FT / 2, COURT_LENGTH_FT / 2), int(6 * _SCALE), _LINE_CLR, 1)
    for y_base, sign in [(0.0, 1), (COURT_LENGTH_FT, -1)]:
        ft_y = y_base + sign * 19.0
        pl   = COURT_WIDTH_FT / 2 - 8.0
        pr   = COURT_WIDTH_FT / 2 + 8.0
        cv2.rectangle(canvas, _px(pl, y_base), _px(pr, ft_y), _LINE_CLR, 1)
        cv2.line(canvas, _px(pl, ft_y), _px(pr, ft_y), _LINE_CLR, 1)
        cv2.circle(canvas, _px(COURT_WIDTH_FT / 2, y_base + sign * 5.25),
                   int(0.75 * _SCALE), _LINE_CLR, 1)
    return canvas


_BLANK_COURT = _blank_court()


def _draw_court(positions: list[tuple[float, float, int | None]], h_age: int) -> np.ndarray:
    canvas = _BLANK_COURT.copy()
    for x_ft, y_ft, team in positions:
        x_ft = max(0.0, min(float(x_ft), COURT_WIDTH_FT))
        y_ft = max(0.0, min(float(y_ft), COURT_LENGTH_FT))
        color = _TEAM_BGR.get(team, _UNKNOWN) if team is not None else _UNKNOWN
        cv2.circle(canvas, _px(x_ft, y_ft), 7, color, -1)
        cv2.circle(canvas, _px(x_ft, y_ft), 7, (0, 0, 0), 1)
    label = f"H_age={h_age}" if h_age > 0 else "H: live"
    cv2.putText(canvas, label, (_PAD, _CH - _PAD), _FONT, 0.55, _LINE_CLR, 1)
    return canvas


def _annotate(frame: np.ndarray, tracked, team_of: dict) -> np.ndarray:
    out = frame.copy()
    for td in tracked:
        color = _TEAM_BGR.get(team_of.get(td.tracker_id), _UNKNOWN)
        x1, y1, x2, y2 = int(td.x1), int(td.y1), int(td.x2), int(td.y2)
        cv2.rectangle(out, (x1, y1), (x2, y2), color, 2)
        label = f"#{td.tracker_id}"
        (tw, th), _ = cv2.getTextSize(label, _FONT, 0.55, 2)
        cv2.rectangle(out, (x1, y1 - th - 6), (x1 + tw + 4, y1), color, -1)
        cv2.putText(out, label, (x1 + 2, y1 - 4), _FONT, 0.55, (0, 0, 0), 2)
    return out


def run_pipeline(
    input_path: str,
    output_path: str,
    progress_callback: "Callable[[float], None] | None" = None,
) -> None:
    """Process a basketball game video and write the top-down side-by-side animation.

    Requires ROBOFLOW_API_KEY in the environment.
    """
    cap = cv2.VideoCapture(input_path)
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open video: {input_path}")

    fw  = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    fh  = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

    scale   = fh / _CH
    panel_w = int(_CW * scale)
    out_w   = fw + panel_w

    # H.264 (avc1) so the output plays in browser <video> elements.
    # mp4v (MPEG-4 Part 2) is not decodable by Chrome/Safari.
    writer = cv2.VideoWriter(
        output_path, cv2.VideoWriter_fourcc(*"avc1"), fps, (out_w, fh),
    )

    tracker    = PlayerTracker(frame_rate=fps)
    classifier = TeamClassifier()
    # Automatic per-frame homography from court keypoints — no calibration file,
    # so it works on arbitrary uploaded videos. Interface-compatible with the
    # old HomographyEstimator (update / has_homography / transform / H_age).
    estimator  = KeypointHomographyEstimator()
    team_of: dict[int, int] = {}
    inside_frames:  dict[int, int] = {}
    outside_frames: dict[int, int] = {}
    excluded_ids:   set[int] = set()

    frame_idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break

        detections = detect_players(frame)
        tracked    = tracker.update(detections)

        for td in tracked:
            classifier.observe(td.tracker_id, frame, td)
            team = classifier.get_team(td.tracker_id)
            if team is not None:
                team_of[td.tracker_id] = team

        estimator.update(frame)

        world_pts: list[tuple[float, float, int | None]] = []
        if estimator.has_homography and tracked:
            feet  = np.array([[(td.x1 + td.x2) / 2, td.y2] for td in tracked], dtype=np.float32)
            world = estimator.transform(feet)
            if world is not None:
                for td, (wx, wy) in zip(tracked, world):
                    tid = td.tracker_id
                    if tid in excluded_ids:
                        continue
                    near = _in_bounds(float(wx), float(wy))
                    inside_frames[tid]  = inside_frames.get(tid, 0) + (1 if near else 0)
                    outside_frames[tid] = outside_frames.get(tid, 0) + (0 if near else 1)
                    obs = inside_frames.get(tid, 0) + outside_frames.get(tid, 0)
                    if obs >= _MIN_FRAMES and outside_frames.get(tid, 0) / obs >= _OUTSIDE_RATIO:
                        excluded_ids.add(tid)
                        continue
                    if 0 <= wx <= COURT_WIDTH_FT and 0 <= wy <= COURT_LENGTH_FT:
                        world_pts.append((float(wx), float(wy), team_of.get(tid)))

        cam_panel   = _annotate(frame, tracked, team_of)
        court_panel = _draw_court(world_pts, estimator.H_age)
        court_panel = cv2.resize(court_panel, (panel_w, fh), interpolation=cv2.INTER_LINEAR)
        writer.write(np.hstack([cam_panel, court_panel]))

        frame_idx += 1
        if progress_callback is not None and total > 0:
            progress_callback(min(frame_idx / total, 1.0))

    cap.release()
    writer.release()


def extract_frame(video_path: str, out_path: str, at_seconds: float = 1.0) -> bool:
    """Write a single JPEG frame (~at_seconds in) from video_path. Returns success."""
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return False
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    cap.set(cv2.CAP_PROP_POS_FRAMES, int(fps * at_seconds))
    ok, frame = cap.read()
    if not ok:
        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
        ok, frame = cap.read()
    cap.release()
    if not ok:
        return False
    return bool(cv2.imwrite(out_path, frame))
