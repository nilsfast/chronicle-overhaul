import datetime
import logging

from worker.celery_app import celery_app
from api.calendars.schemas import CalendarRead
from api.db.session import SessionLocal
from api.db.models import CalendarProfile as ProfileModel
from api.sync.engine import SyncEngine
from api.sync.targets import CaldavTarget
from api.profiles.schemas import Profile
from api.sync.scheduler import (
    DEFAULT_HORIZON_DAYS,
    DEFAULT_WORK_END_HOUR,
    DEFAULT_WORK_START_HOUR,
    update_schedule,
)


def _resolve_task_sync_target(profile: Profile) -> CaldavTarget | None:
    """The calendar scheduled tasks are written to.

    Restricted to the profile's main calendar or one of its calendar
    sources — those are the only calendars serialized onto the `Profile`
    payload handed to this Celery task, so anything else can't be resolved
    here without an extra DB round-trip. Must resolve to a real (non-virtual)
    CalDAV calendar — there's nowhere else Chronicle can write events.
    """
    task_sync = profile.task_sync_config
    target_calendar_id = task_sync.target_calendar_id if task_sync else None

    target_calendar: CalendarRead | None
    if target_calendar_id is None:
        target_calendar = profile.main_calendar
    elif (
        profile.main_calendar is not None
        and target_calendar_id == profile.main_calendar.id
    ):
        target_calendar = profile.main_calendar
    else:
        target_calendar = next(
            (
                source.calendar
                for source in profile.calendar_sources
                if source.calendar.id == target_calendar_id
            ),
            None,
        )

    if target_calendar is None:
        logging.error(
            f"Task-sync target calendar {target_calendar_id} not found on profile"
        )
        return None

    if target_calendar.type != "caldav":
        logging.error(
            f"Task-sync target calendar {target_calendar.id} is not a CalDAV "
            f"calendar (type={target_calendar.type!r})"
        )
        return None

    return CaldavTarget(
        target_calendar.url, target_calendar.username, target_calendar.password
    )


@celery_app.task(name="app.tasks.sync_profile", pydantic=True)
def sync_profile(profile: Profile):
    try:
        if (
            profile.main_calendar is not None
            and profile.main_calendar.type != "virtual"
        ):
            SyncEngine(profile).run()
        else:
            logging.info(
                "Main calendar is virtual — nothing to write, the feed is "
                "computed on read instead (see GET /api/feed/{token}.ics)"
            )

        task_sync = profile.task_sync_config
        if task_sync is not None and not task_sync.enabled:
            logging.info("Task sync disabled for profile, skipping schedule update")
            return

        target = _resolve_task_sync_target(profile)
        if target is None:
            return

        logging.info("Starting schedule update")
        update_schedule(
            target,
            profile.tasks,
            horizon_days=task_sync.horizon_days if task_sync else DEFAULT_HORIZON_DAYS,
            work_day=(
                (task_sync.work_start_hour, task_sync.work_end_hour)
                if task_sync
                else (DEFAULT_WORK_START_HOUR, DEFAULT_WORK_END_HOUR)
            ),
        )
    except Exception as e:
        logging.error(f"Sync failed: {e}")


@celery_app.task(name="app.tasks.dispatch_due_syncs")
def dispatch_due_syncs():
    """Celery-beat entrypoint: fire `sync_profile` for every profile whose
    `next_sync_at` has passed, then advance it by its own interval.

    Runs its own DB session directly (there's no request/Depends context
    here, unlike the API routers).
    """
    now = datetime.datetime.now(datetime.timezone.utc)
    db = SessionLocal()
    try:
        due_profiles = (
            db.query(ProfileModel)
            .filter(
                ProfileModel.sync_interval_minutes.isnot(None),
                ProfileModel.next_sync_at.isnot(None),
                ProfileModel.next_sync_at <= now,
            )
            .all()
        )
        for profile in due_profiles:
            logging.info(f"Dispatching due sync for profile {profile.id}")
            sync_profile.delay(Profile.model_validate(profile).model_dump())
            profile.next_sync_at = now + datetime.timedelta(
                minutes=profile.sync_interval_minutes
            )
        db.commit()
    finally:
        db.close()
