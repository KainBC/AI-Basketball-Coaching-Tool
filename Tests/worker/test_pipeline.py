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
