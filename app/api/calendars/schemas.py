from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

# "caldav"/"ical" are readable (and, for caldav, writable) sources with a
# real URL. "virtual" has no backing URL at all — it's a placeholder
# main_calendar for profiles that are only ever read through the .ics feed
# and never synced/written to.
CalendarType = Literal["caldav", "ical", "virtual"]


def require_url_unless_virtual(type: str, url: str | None) -> None:
    if type == "virtual":
        if url:
            raise ValueError("virtual calendars cannot have a url")
    elif not url:
        raise ValueError(f"url is required for {type!r} calendars")


class CalendarCreate(BaseModel):
    type: CalendarType = Field(...)
    url: str | None = Field(None)
    username: str | None = Field(None)
    password: str | None = Field(None)

    @model_validator(mode="after")
    def _check_url(self) -> "CalendarCreate":
        require_url_unless_virtual(self.type, self.url)
        return self


class CalendarRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    slug: str | None = None
    type: str
    url: str | None
    username: str | None
    password: str | None
