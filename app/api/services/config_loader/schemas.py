from pydantic import BaseModel, Field

from api.schemas import Rule


class ConfigCalendar(BaseModel):
    slug: str = Field(..., min_length=1)
    type: str
    url: str
    username: str | None = None
    password: str | None = None


class ConfigSource(BaseModel):
    # References a ConfigCalendar.slug (either in this file or already
    # existing in the database).
    calendar: str
    ruleset: list[Rule] = []


class ConfigTaskSync(BaseModel):
    enabled: bool = True
    # References a ConfigCalendar.slug; None means "use the profile's main
    # calendar" (see TaskSyncConfig.target_calendar_id).
    target_calendar: str | None = None
    horizon_days: int = Field(14, gt=0)
    work_start_hour: int = Field(9, ge=0, le=23)
    work_end_hour: int = Field(17, ge=0, le=23)


class ConfigProfile(BaseModel):
    slug: str = Field(..., min_length=1)
    name: str
    main_calendar: str
    sync_interval_minutes: int | None = Field(None, gt=0)
    feed_enabled: bool = False
    sources: list[ConfigSource] = []
    task_sync: ConfigTaskSync | None = None


class ConfigFile(BaseModel):
    calendars: list[ConfigCalendar] = []
    profiles: list[ConfigProfile] = []
