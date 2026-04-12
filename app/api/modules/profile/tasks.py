from app.worker.celery_app import celery_app
from api.services.sync_service.sync_engine import SyncEngine
from api.schemas import Profile
import logging

from api.services.sync_service.scheduler import update_schedule


@celery_app.task(name="app.tasks.sync_profile", pydantic=True)
def sync_profile(profile: Profile):
    try:
        engine = SyncEngine(profile)
        engine.run()

        logging.info("Sync completed successfully, starting schedule update")
        # Schedule the tasks
        update_schedule(engine.target, profile.tasks)
    except Exception as e:
        logging.error(f"Sync failed: {e}")
