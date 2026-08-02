import datetime
import logging

import caldav

from api.sync.types import NormalizedEvent
from api.sync.sources import IcsSource, LocalSource
from api.sync.engine import apply_rules
from api.sync.targets import CALDAV_TIMEOUT_SECONDS


def _as_aware_datetime(value: datetime.date | datetime.datetime) -> datetime.datetime:
    if isinstance(value, datetime.datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=datetime.timezone.utc)
        return value
    return datetime.datetime.combine(
        value, datetime.time.min, tzinfo=datetime.timezone.utc
    )


def _overlaps(
    event: NormalizedEvent, start: datetime.datetime, end: datetime.datetime
) -> bool:
    return (
        _as_aware_datetime(event.dtend) > start
        and _as_aware_datetime(event.dtstart) < end
    )


def fetch_calendar_events(
    calendar, start: datetime.datetime, end: datetime.datetime
) -> list[NormalizedEvent]:
    """Read normalized events for a calendar config within [start, end)."""
    if calendar.type == "local":
        events = [norm for norm, _ in LocalSource(calendar.id).fetch()]
        return [event for event in events if _overlaps(event, start, end)]

    if calendar.type == "ical":
        events = [norm for norm, _ in IcsSource(calendar.url).fetch()]
        return [event for event in events if _overlaps(event, start, end)]

    if calendar.type == "caldav":
        client = caldav.DAVClient(
            url=calendar.url,
            username=calendar.username,
            password=calendar.password,
            timeout=CALDAV_TIMEOUT_SECONDS,
        )
        dav_calendar = client.calendar(url=calendar.url)
        normalized = []
        for raw_event in dav_calendar.date_search(start, end):
            component = raw_event.component
            normalized.append(
                NormalizedEvent(
                    uid=str(component.get("UID")),
                    summary=str(component.get("summary", "")),
                    description=str(component.get("description", "")),
                    dtstart=component["dtstart"].dt,
                    dtend=component["dtend"].dt,
                )
            )
        return normalized

    raise ValueError(f"Unsupported calendar type: {calendar.type}")


def fetch_profile_events(
    profile, start: datetime.datetime, end: datetime.datetime
) -> tuple[list[dict], list[str]]:
    """Fetch and merge events from a profile's main calendar and its sources.

    Returns (items, errors). Items are dicts of {event, calendar_label, badge}.
    A calendar that fails to fetch (network error, bad credentials, ...) is
    reported in `errors` rather than failing the whole view. Source events
    (not the main calendar) have their configured ruleset applied, same as
    a real sync run — `exclude`d events are dropped here too.
    """
    items: list[dict] = []
    errors: list[str] = []

    if profile.main_calendar is not None:
        try:
            for event in fetch_calendar_events(profile.main_calendar, start, end):
                items.append(
                    {"event": event, "calendar_label": "Main", "badge": "purple"}
                )
        except Exception as exc:
            logging.warning(f"Failed to fetch main calendar events: {exc}")
            label = profile.main_calendar.url or profile.main_calendar.id
            errors.append(f"Main calendar ({label})")

    for source in profile.calendar_sources:
        try:
            for event in fetch_calendar_events(source.calendar, start, end):
                final_event = apply_rules(event, source.ruleset)
                if final_event is None:
                    continue
                items.append(
                    {
                        "event": final_event,
                        "calendar_label": source.calendar.type,
                        "badge": "neutral",
                    }
                )
        except Exception as exc:
            logging.warning(f"Failed to fetch source calendar events: {exc}")
            errors.append(source.calendar.url or source.calendar.id)

    items.sort(key=lambda item: _as_aware_datetime(item["event"].dtstart))
    return items, errors
