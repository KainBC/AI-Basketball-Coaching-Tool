def test_celery_app_importable():
    from Backend.worker.celery_app import celery_app
    assert celery_app.main == "basketball_worker"

def test_celery_app_uses_redis_broker():
    from Backend.worker.celery_app import celery_app
    broker = celery_app.conf.broker_url
    assert broker.startswith("redis://")
