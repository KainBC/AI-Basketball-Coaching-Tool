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
