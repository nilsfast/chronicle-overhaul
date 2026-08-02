from pydantic import BaseModel, Field, model_validator

from api.calendars.schemas import CalendarType, require_url_unless_virtual
from api.sync.types import Rule


class ConfigCalendar(BaseModel):
    slug: str = Field(..., min_length=1)
    type: CalendarType
    url: str | None = None
    username: str | None = None
    password: str | None = None

    @model_validator(mode="after")
    def _check_url(self) -> "ConfigCalendar":
        require_url_unless_virtual(self.type, self.url)
        return self


class ConfigSource(BaseModel):
    # References a ConfigCalendar.slug (either in this file or already
    # existing in the database).
    calendar: str
    ruleset: list[Rule] = []


class ConfigTaskSync(BaseModel):
    enabled: bool = True
    # References a ConfigCalendar.slug; None means "use the profile's main
    # calendar" (see TaskSyncConfig.target_calendar_id). Either way, the
    # resolved calendar must be a real (non-virtual) CalDAV calendar.
    target_calendar: str | None = None
    horizon_days: int = Field(14, gt=0)
    work_start_hour: int = Field(9, ge=0, le=23)
    work_end_hour: int = Field(17, ge=0, le=23)


class ConfigProfile(BaseModel):
    slug: str = Field(..., min_length=1)
    name: str
    main_calendar: str
    sync_interval_minutes: int | None = Field(None, gt=0)
    # Explicit token for this profile's public .ics subscribe feed at
    # GET /api/feed/{feed_token}.ics — set here so the URL is known upfront
    # instead of having to fetch it via GET /api/profile/{id} after the
    # fact. None (the default) means no feed for this profile; changing or
    # removing the token on a reload rotates/disables it, same as
    # POST /api/profile/{id}/feed/rotate would.
    feed_token: str | None = Field(None, min_length=1)
    sources: list[ConfigSource] = []
    task_sync: ConfigTaskSync | None = None


class ConfigFile(BaseModel):
    calendars: list[ConfigCalendar] = []
    profiles: list[ConfigProfile] = []
