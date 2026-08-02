import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from api.services.profile.tasks import sync_profile
from api.services.sync_service.scheduler import (
    DEFAULT_HORIZON_DAYS,
    DEFAULT_WORK_END_HOUR,
    DEFAULT_WORK_START_HOUR,
)
from api.core.auth import verify_api_key, auth_responses
from api.db.session import get_db
from api.models import (
    CalendarProfile as ProfileModel,
    CalendarSource,
    Calendar,
    TaskSyncConfig as TaskSyncConfigModel,
)
from api.schemas import (
    ProfileCreate,
    Source,
    ProfileReadShort,
    SourceCreate,
    Profile,
    TaskSyncConfig,
    TaskSyncConfigUpdate,
)


def _get_profile_or_404(profile_id: str, db: Session) -> ProfileModel:
    profile = (
        db.query(ProfileModel)
        .options(joinedload(ProfileModel.calendar_sources))
        .filter(ProfileModel.id == profile_id)
        .first()
    )
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found"
        )
    return profile


def _get_calendar_or_404(calendar_id: str, db: Session) -> Calendar:
    calendar = db.query(Calendar).filter(Calendar.id == calendar_id).first()
    if not calendar:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Calendar not found"
        )
    return calendar


def _apply_sync_interval(
    profile: ProfileModel, sync_interval_minutes: int | None
) -> None:
    profile.sync_interval_minutes = sync_interval_minutes
    if sync_interval_minutes is None:
        profile.next_sync_at = None
    elif profile.next_sync_at is None:
        # Newly enabled (or never scheduled before): due immediately, the
        # next dispatch_due_syncs tick picks it up.
        profile.next_sync_at = datetime.now(timezone.utc)


def _get_source_or_404(profile_id: str, source_id: str, db: Session) -> CalendarSource:
    source = (
        db.query(CalendarSource)
        .join(ProfileModel)
        .filter(
            CalendarSource.id == source_id,
            ProfileModel.id == profile_id,
        )
        .first()
    )
    if not source:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Source not found"
        )
    return source


profile_router = APIRouter(
    dependencies=[Depends(verify_api_key)],
    responses=auth_responses,
)


@profile_router.get(
    "", response_model=list[ProfileReadShort], operation_id="list_profiles"
)
def list_profiles(
    db: Session = Depends(get_db),
):
    return (
        db.query(ProfileModel).options(joinedload(ProfileModel.calendar_sources)).all()
    )


@profile_router.get("/{profile_id}", response_model=Profile, operation_id="get_profile")
def get_profile(
    profile_id: str,
    db: Session = Depends(get_db),
):
    return _get_profile_or_404(profile_id, db)


@profile_router.post(
    "",
    response_model=ProfileReadShort,
    status_code=status.HTTP_201_CREATED,
    operation_id="create_profile",
)
def create_profile(
    profile_data: ProfileCreate,
    db: Session = Depends(get_db),
):
    new_profile = ProfileModel(
        name=profile_data.name,
        main_calendar_id=profile_data.main_calendar_id,
        feed_token=secrets.token_urlsafe(32),
    )
    _apply_sync_interval(new_profile, profile_data.sync_interval_minutes)
    db.add(new_profile)
    db.commit()
    db.refresh(new_profile)
    return new_profile


@profile_router.delete(
    "/{profile_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="delete_profile",
)
def delete_profile(
    profile_id: str,
    db: Session = Depends(get_db),
):
    profile = _get_profile_or_404(profile_id, db)
    db.delete(profile)
    db.commit()


@profile_router.put(
    "/{profile_id}", response_model=ProfileReadShort, operation_id="update_profile"
)
def update_profile(
    profile_id: str,
    profile_data: ProfileCreate,
    db: Session = Depends(get_db),
):
    profile = _get_profile_or_404(profile_id, db)
    profile.name = profile_data.name
    profile.main_calendar_id = profile_data.main_calendar_id
    _apply_sync_interval(profile, profile_data.sync_interval_minutes)
    db.commit()
    db.refresh(profile)
    return profile


@profile_router.get(
    "/{profile_id}/source",
    response_model=list[Source],
    operation_id="list_profile_sources",
)
def list_profile_sources(
    profile_id: str,
    db: Session = Depends(get_db),
):
    profile = _get_profile_or_404(profile_id, db)
    return profile.calendar_sources


@profile_router.post(
    "/{profile_id}/source",
    status_code=status.HTTP_201_CREATED,
    operation_id="add_profile_source",
    response_model=Source,
)
def add_profile_source(
    profile_id: str,
    source_data: SourceCreate,
    db: Session = Depends(get_db),
):
    profile = _get_profile_or_404(profile_id, db)
    calendar = _get_calendar_or_404(source_data.calendar_id, db)

    new_source = CalendarSource(
        profile_id=profile.id, calendar_id=calendar.id, ruleset=[]
    )
    db.add(new_source)
    db.commit()
    db.refresh(new_source)
    return new_source


@profile_router.delete(
    "/{profile_id}/source/{source_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="delete_profile_source",
)
def delete_profile_source(
    profile_id: str,
    source_id: str,
    db: Session = Depends(get_db),
):
    source = _get_source_or_404(profile_id, source_id, db)
    db.delete(source)
    db.commit()


@profile_router.post(
    "/{profile_id}/sync",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="sync_profile",
)
def request_sync_profile(
    profile_id: str,
    db: Session = Depends(get_db),
):
    profile = _get_profile_or_404(profile_id, db)
    profile_data = Profile.model_validate(profile).model_dump()
    sync_profile.delay(profile_data)


@profile_router.get(
    "/{profile_id}/task-sync",
    response_model=TaskSyncConfig,
    operation_id="get_task_sync_config",
)
def get_task_sync_config(
    profile_id: str,
    db: Session = Depends(get_db),
):
    profile = _get_profile_or_404(profile_id, db)
    if profile.task_sync_config is not None:
        return profile.task_sync_config
    # No row yet: report the defaults `sync_profile` would actually use,
    # without persisting anything.
    return TaskSyncConfig(
        target_calendar_id=profile.main_calendar_id,
        horizon_days=DEFAULT_HORIZON_DAYS,
        work_start_hour=DEFAULT_WORK_START_HOUR,
        work_end_hour=DEFAULT_WORK_END_HOUR,
    )


@profile_router.put(
    "/{profile_id}/task-sync",
    response_model=TaskSyncConfig,
    operation_id="update_task_sync_config",
)
def update_task_sync_config(
    profile_id: str,
    config_data: TaskSyncConfigUpdate,
    db: Session = Depends(get_db),
):
    profile = _get_profile_or_404(profile_id, db)

    if config_data.target_calendar_id is not None:
        _get_calendar_or_404(config_data.target_calendar_id, db)

    config = profile.task_sync_config
    if config is None:
        config = TaskSyncConfigModel(
            profile_id=profile.id,
            target_calendar_id=profile.main_calendar_id,
        )
        db.add(config)

    if config_data.enabled is not None:
        config.enabled = config_data.enabled
    if config_data.target_calendar_id is not None:
        config.target_calendar_id = config_data.target_calendar_id
    if config_data.horizon_days is not None:
        config.horizon_days = config_data.horizon_days
    if config_data.work_start_hour is not None:
        config.work_start_hour = config_data.work_start_hour
    if config_data.work_end_hour is not None:
        config.work_end_hour = config_data.work_end_hour

    db.commit()
    db.refresh(config)
    return config


@profile_router.post(
    "/{profile_id}/feed/rotate",
    response_model=ProfileReadShort,
    operation_id="rotate_profile_feed_token",
)
def rotate_profile_feed_token(
    profile_id: str,
    db: Session = Depends(get_db),
):
    """Issue a new feed token, invalidating any previously shared subscribe URL."""
    profile = _get_profile_or_404(profile_id, db)
    profile.feed_token = secrets.token_urlsafe(32)
    db.commit()
    db.refresh(profile)
    return profile
