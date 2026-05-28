# team_classifier.py Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement `Backend/src/team_classifier.py` — a `TeamClassifier` class that assigns each tracked player ID to Team 0 or Team 1 by clustering dominant jersey colours with KMeans.

**Architecture:** On first `observe(tracker_id, frame, detection)` call per ID, the classifier crops the jersey region (top half, inner 80% width), extracts the dominant colour with KMeans(k=1), and stores it. After every new colour, if ≥2 IDs are stored, KMeans(k=2) re-clusters all colours and back-fills `_teams` for every known ID. `get_team(tracker_id)` returns 0, 1, or None.

**Tech Stack:** `scikit-learn==1.8.0` (KMeans), `opencv-python` (resize), `numpy`.

---

## File Map

| File | Action | Purpose |
|---|---|---|
| `Backend/src/team_classifier.py` | Implement | `TeamClassifier` class |
| `Tests/test_team_classifier.py` | Create | Unit tests (TDD) |

---

### Task 1: Write failing tests

**Files:**
- Create: `Tests/test_team_classifier.py`

- [ ] **Step 1: Create `Tests/test_team_classifier.py`**

```python
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pytest
from Backend.src.tracking import TrackedDetection
from Backend.src.team_classifier import TeamClassifier


def _det(x1=0.0, y1=0.0, x2=100.0, y2=100.0, tracker_id=0):
    return TrackedDetection(
        x1=float(x1), y1=float(y1), x2=float(x2), y2=float(y2),
        confidence=0.9, tracker_id=tracker_id,
    )


def _solid(color_bgr, height=200, width=200):
    frame = np.zeros((height, width, 3), dtype=np.uint8)
    frame[:] = color_bgr
    return frame


RED  = _solid((0, 0, 255))    # pure red in BGR
BLUE = _solid((255, 0, 0))    # pure blue in BGR


def test_get_team_returns_none_before_two_ids():
    clf = TeamClassifier()
    clf.observe(0, RED, _det(tracker_id=0))
    assert clf.get_team(0) is None


def test_unknown_id_returns_none():
    clf = TeamClassifier()
    assert clf.get_team(99) is None


def test_backfill_classifies_first_id():
    clf = TeamClassifier()
    clf.observe(0, RED, _det(tracker_id=0))
    assert clf.get_team(0) is None       # only 1 colour stored
    clf.observe(1, BLUE, _det(tracker_id=1))
    assert clf.get_team(0) is not None   # back-filled after second ID
    assert clf.get_team(1) is not None


def test_two_distinct_colours_get_different_teams():
    clf = TeamClassifier()
    clf.observe(0, RED, _det(tracker_id=0))
    clf.observe(1, BLUE, _det(tracker_id=1))
    assert clf.get_team(0) != clf.get_team(1)


def test_similar_colours_get_same_team():
    clf = TeamClassifier()
    red1 = _solid((0, 0, 200))
    red2 = _solid((0, 0, 230))
    clf.observe(0, red1, _det(tracker_id=0))
    clf.observe(1, red2, _det(tracker_id=1))
    clf.observe(2, BLUE,  _det(tracker_id=2))
    clf.observe(3, BLUE,  _det(tracker_id=3))
    assert clf.get_team(0) == clf.get_team(1)   # both red → same team
    assert clf.get_team(2) == clf.get_team(3)   # both blue → same team
    assert clf.get_team(0) != clf.get_team(2)   # red vs blue → different teams


def test_observe_noop_for_seen_id():
    clf = TeamClassifier()
    clf.observe(0, RED,  _det(tracker_id=0))
    clf.observe(0, BLUE, _det(tracker_id=0))  # ignored — ID already seen
    clf.observe(1, BLUE, _det(tracker_id=1))
    # ID 0 colour was red (first observe); ID 1 is blue → different teams
    assert clf.get_team(0) != clf.get_team(1)


def test_degenerate_crop_skips_silently():
    clf = TeamClassifier()
    # Bbox completely outside a 100×100 frame — crop clamps to zero area
    det = _det(x1=190.0, y1=190.0, x2=250.0, y2=250.0, tracker_id=0)
    frame = _solid((0, 255, 0), height=100, width=100)
    clf.observe(0, frame, det)   # should not raise
    assert clf.get_team(0) is None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
```

- [ ] **Step 2: Run tests to confirm ImportError**

```bash
source .venv/bin/activate
pytest Tests/test_team_classifier.py -v
```

Expected: `ImportError: cannot import name 'TeamClassifier' from 'Backend.src.team_classifier'`

---

### Task 2: Implement `TeamClassifier`

**Files:**
- Modify: `Backend/src/team_classifier.py`

- [ ] **Step 1: Write the full implementation**

```python
from __future__ import annotations

import cv2
import numpy as np
from sklearn.cluster import KMeans

from Backend.src.tracking import TrackedDetection


class TeamClassifier:
    def __init__(self) -> None:
        self._colours: dict[int, np.ndarray] = {}
        self._teams: dict[int, int] = {}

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
        self._colours[tracker_id] = km.cluster_centers_[0]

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
        for i, label in zip(ids, km.labels_):
            self._teams[i] = int(label)
```

- [ ] **Step 2: Run the tests**

```bash
pytest Tests/test_team_classifier.py -v
```

Expected:
```
Tests/test_team_classifier.py::test_get_team_returns_none_before_two_ids PASSED
Tests/test_team_classifier.py::test_unknown_id_returns_none PASSED
Tests/test_team_classifier.py::test_backfill_classifies_first_id PASSED
Tests/test_team_classifier.py::test_two_distinct_colours_get_different_teams PASSED
Tests/test_team_classifier.py::test_similar_colours_get_same_team PASSED
Tests/test_team_classifier.py::test_observe_noop_for_seen_id PASSED
Tests/test_team_classifier.py::test_degenerate_crop_skips_silently PASSED

7 passed
```

- [ ] **Step 3: Commit**

```bash
git add Backend/src/team_classifier.py Tests/test_team_classifier.py
git commit -m "feat: implement TeamClassifier with KMeans jersey colour clustering"
```

---

### Task 3: Smoke-test full suite

**Files:**
- Read: none — verification only

- [ ] **Step 1: Run the full test suite**

```bash
source .venv/bin/activate
pytest Tests/ -v
```

Expected: all 15 tests pass (8 from `test_tracking.py`, 7 from `test_team_classifier.py`). `test_detection.py` has no pytest-style tests so it won't be collected.

- [ ] **Step 2: Verify import from project root**

```bash
python -c "from Backend.src.team_classifier import TeamClassifier; print('OK')"
```

Expected: `OK`

- [ ] **Step 3: Commit any fixups (skip if none needed)**

```bash
git add -p
git commit -m "fix: <describe what was fixed>"
```

If everything passed first try, skip — no empty commits.
