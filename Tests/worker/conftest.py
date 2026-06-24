import os
import pytest

os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")

@pytest.fixture(autouse=True, scope="session")
def celery_eager_mode():
    from Backend.worker.celery_app import celery_app
    celery_app.conf.task_always_eager = True
    celery_app.conf.task_eager_propagates = True
    yield
