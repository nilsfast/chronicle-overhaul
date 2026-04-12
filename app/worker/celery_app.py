from celery import Celery
from api.core.config import settings

celery_app = Celery(
    "celery_app",
    broker=settings.WORKER_BROKER_URL,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
)

# Automatically discover tasks in modules
celery_app.autodiscover_tasks(["app.modules.profile.tasks"])
