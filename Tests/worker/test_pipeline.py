def test_run_pipeline_is_callable():
    from Backend.worker.pipeline import run_pipeline
    import inspect
    sig = inspect.signature(run_pipeline)
    params = list(sig.parameters)
    assert "input_path" in params
    assert "output_path" in params
