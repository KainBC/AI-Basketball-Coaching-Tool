import cv2


def test_run_pipeline_is_callable():
    from Backend.worker.pipeline import run_pipeline
    import inspect
    sig = inspect.signature(run_pipeline)
    params = list(sig.parameters)
    assert "input_path" in params
    assert "output_path" in params


def test_run_pipeline_produces_output(synthetic_video, mock_detection, tmp_path):
    # Runs the real detect -> track -> classify -> homography -> render loop
    # offline (detection mocked). Would raise TypeError if the pipeline still
    # constructed the calibration-requiring HomographyEstimator().
    from Backend.worker.pipeline import run_pipeline

    out = tmp_path / "out.mp4"
    run_pipeline(synthetic_video, str(out))

    assert out.exists() and out.stat().st_size > 0
    cap = cv2.VideoCapture(str(out))
    frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    cap.release()
    assert frames > 0


def test_draw_court_returns_landscape_frame():
    # _draw_court owns the output orientation so the H_age overlay is stamped
    # after rotation and reads horizontally, not sideways up the edge.
    from Backend.worker.pipeline import _draw_court

    frame = _draw_court([(25.0, 47.0, 0)], 0)

    assert frame.shape == (440, 792, 3)


def test_run_pipeline_writes_court_only_frames(synthetic_video, mock_detection, tmp_path):
    # The output is the top-down court alone (rotated to landscape), NOT the
    # camera panel with the court glued onto it. Pinning the exact frame size
    # catches a regression back to the hstack composite, whose width would
    # instead depend on the source frame width.
    from Backend.worker.pipeline import run_pipeline

    out = tmp_path / "out.mp4"
    run_pipeline(synthetic_video, str(out))

    cap = cv2.VideoCapture(str(out))
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap.release()

    src = cv2.VideoCapture(synthetic_video)
    src_w = int(src.get(cv2.CAP_PROP_FRAME_WIDTH))
    src.release()

    assert (w, h) == (792, 440)
    assert w < src_w + 440, "output still has a camera panel attached"


def test_run_pipeline_reports_progress(synthetic_video, mock_detection, tmp_path):
    from Backend.worker.pipeline import run_pipeline

    calls: list[float] = []
    out = tmp_path / "out.mp4"
    run_pipeline(synthetic_video, str(out), progress_callback=calls.append)

    assert calls, "progress_callback was never called"
    assert all(0.0 <= f <= 1.0 for f in calls)
    assert calls == sorted(calls)          # monotonically non-decreasing
    assert calls[-1] >= 0.8                # reaches (near) completion


def test_extract_frame_writes_readable_jpeg(synthetic_video, tmp_path):
    import cv2
    from Backend.worker.pipeline import extract_frame
    out = tmp_path / "thumb.jpg"
    assert extract_frame(synthetic_video, str(out)) is True
    assert out.exists() and out.stat().st_size > 0
    cap = cv2.VideoCapture(str(out)); ok, _ = cap.read(); cap.release()
    assert ok
