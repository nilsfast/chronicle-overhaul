from app.worker.celery_app import celery_app

# Entry point for Celery workers
__all__ = ("celery_app",)
