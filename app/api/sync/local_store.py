import fcntl
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, cast

import icalendar

from api.core.config import settings

# One .ics file per local calendar, named by the calendar's own (DB-generated,
# never user-controlled) id — sidesteps any path-traversal concern from
# treating user input as a filename.


def _calendar_path(calendar_id: str) -> Path:
    base = Path(settings.LOCAL_CALENDAR_DIR)
    base.mkdir(parents=True, exist_ok=True)
    return base / f"{calendar_id}.ics"


def _parse_vevents(raw: bytes) -> list[icalendar.Event]:
    if not raw.strip():
        return []
    # walk("VEVENT") is typed as returning the generic Component base class,
    # but filtering by component name means every result actually is one.
    return cast(list[icalendar.Event], icalendar.Calendar.from_ical(raw).walk("VEVENT"))


def read_events(calendar_id: str) -> list[icalendar.Event]:
    """All VEVENTs currently stored for this calendar."""
    path = _calendar_path(calendar_id)
    if not path.exists():
        return []
    with path.open("rb") as f:
        fcntl.flock(f, fcntl.LOCK_SH)
        try:
            raw = f.read()
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)
    return _parse_vevents(raw)


@contextmanager
def mutate_events(calendar_id: str) -> Iterator[list[icalendar.Event]]:
    """Exclusive read-modify-write over a local calendar's VEVENTs.

    Yields the current list of VEVENT components; whatever the list
    contains on exit becomes the new file contents. Held under an
    exclusive file lock for the duration so the API process and Celery
    worker (which both write this file) never interleave.
    """
    path = _calendar_path(calendar_id)
    path.touch(exist_ok=True)
    with path.open("r+b") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            raw = f.read()
            events = _parse_vevents(raw)
            yield events

            cal = icalendar.Calendar()
            cal.add("prodid", "-//Chronicle//chronicle-local//")
            cal.add("version", "2.0")
            for event in events:
                cal.add_component(event)

            f.seek(0)
            f.truncate()
            f.write(cal.to_ical())
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)
