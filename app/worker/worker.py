import sys

from worker.celery_app import celery_app

# Entry point for Celery workers
__all__ = ("celery_app", "main")


def main() -> None:
    """`chronicle-worker` entry point — worker with beat embedded (-B)."""
    celery_app.worker_main(["worker", "-B", "--loglevel=info", *sys.argv[1:]])
