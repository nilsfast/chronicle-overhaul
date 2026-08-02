from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

# "caldav" and "ical" connect to a real external URL ("caldav" is also
# writable). "local" has no URL — it's backed by a .ics file Chronicle
# manages itself (see api/sync/local_store.py), and is both readable and
# writable, for when you want a real synced/scheduled-into calendar without
# running an external CalDAV server.
CalendarType = Literal["caldav", "ical", "local"]


def require_url_unless_local(type: str, url: str | None) -> None:
    if type == "local":
        if url:
            raise ValueError("local calendars cannot have a url")
    elif not url:
        raise ValueError(f"url is required for {type!r} calendars")


class CalendarCreate(BaseModel):
    type: CalendarType = Field(...)
    url: str | None = Field(None)
    username: str | None = Field(None)
    password: str | None = Field(None)

    @model_validator(mode="after")
    def _check_url(self) -> "CalendarCreate":
        require_url_unless_local(self.type, self.url)
        return self


class CalendarRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    slug: str | None = None
    type: str
    url: str | None
    username: str | None
    password: str | None
