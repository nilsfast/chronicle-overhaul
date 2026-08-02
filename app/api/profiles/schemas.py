from pydantic import BaseModel, Field, ConfigDict, AliasChoices

from datetime import datetime

from api.calendars.schemas import CalendarRead
from api.sync.types import Rule

# Task lives here rather than in api.tasks.schemas: Task and Profile embed
# each other (Task.profile, Profile.tasks), so splitting them across
# packages would just create a circular import between the two schema
# modules. api.tasks.router imports Task/TaskCreate/UpdateTask from here.


class ProfileCreate(BaseModel):
    name: str = Field(...)
    main_calendar_id: str = Field(
        ..., validation_alias=AliasChoices("main_calendar_id", "main_calendar")
    )
    # Minutes between automatic syncs; null (the default) means manual-only
    # (trigger via POST /profile/{id}/sync).
    sync_interval_minutes: int | None = Field(None, gt=0)


class ProfileReadShort(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    slug: str | None = None
    name: str
    main_calendar_id: str | None
    sync_interval_minutes: int | None = None
    next_sync_at: datetime | None = None
    feed_token: str | None = None


class ProfileReadFull(ProfileReadShort):
    main_calendar: CalendarRead | None


class Source(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    calendar_id: str
    calendar: CalendarRead
    ruleset: list[Rule]


class SourceCreate(BaseModel):
    calendar_id: str = Field(
        ..., validation_alias=AliasChoices("calendar_id", "calendar")
    )


class TaskSyncConfig(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str | None = None
    enabled: bool = True
    target_calendar_id: str | None = None
    horizon_days: int = 14
    work_start_hour: int = 9
    work_end_hour: int = 17


class TaskSyncConfigUpdate(BaseModel):
    enabled: bool | None = None
    target_calendar_id: str | None = None
    horizon_days: int | None = Field(None, gt=0)
    work_start_hour: int | None = Field(None, ge=0, le=23)
    work_end_hour: int | None = Field(None, ge=0, le=23)


class Task(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    completed: bool
    title: str
    description: str | None = None
    due_date: datetime | None = None
    duration: int = 30
    not_before: datetime | None = None
    priority: int = 3
    profile: ProfileReadShort | None = None
    profile_id: str | None = None


class TaskCreate(BaseModel):
    title: str
    description: str | None = None
    due_date: datetime | None = None
    duration: int | None = 30
    not_before: datetime | None = None
    priority: int | None = 3
    profile_id: str | None = None


class UpdateTask(BaseModel):
    title: str | None = None
    description: str | None = None
    due_date: datetime | None = None
    duration: int | None = None
    not_before: datetime | None = None
    priority: int | None = None
    profile_id: str | None = None
    completed: bool | None = None


class Profile(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    slug: str | None = None
    name: str
    main_calendar: CalendarRead | None
    calendar_sources: list[Source] = []
    tasks: list[Task] = []
    task_sync_config: TaskSyncConfig | None = None
    sync_interval_minutes: int | None = None
    next_sync_at: datetime | None = None
    feed_token: str | None = None


class TaskEvent(BaseModel):
    id: str
    title: str
    description: str | None = None
    start: datetime
    end: datetime
