import logging
import abc
import icalendar
import requests

from api.sync import local_store
from api.sync.types import NormalizedEvent

FETCH_TIMEOUT_SECONDS = 30


class BaseSource(abc.ABC):
    @abc.abstractmethod
    def fetch(self) -> list[tuple[NormalizedEvent, icalendar.Event]]:
        raise NotImplementedError("Must implement fetch method in subclass")


class IcsSource(BaseSource):
    def __init__(self, url: str):
        self.url = url
        logging.info(f"Initialized IcsSource with URL: {self.url}")

    def fetch(self) -> list[tuple[NormalizedEvent, icalendar.Event]]:
        logging.info(f"Fetching ICS events from {self.url}")
        resp = requests.get(self.url, timeout=FETCH_TIMEOUT_SECONDS)
        resp.raise_for_status()

        cal = icalendar.Calendar.from_ical(resp.text)
        events = []

        for component in cal.events:
            norm = NormalizedEvent(
                uid=str(component.get("UID")),
                summary=str(component.get("SUMMARY", "")),
                description=str(component.get("DESCRIPTION", "")),
                dtstart=component.decoded("DTSTART"),
                dtend=component.decoded("DTEND"),
            )
            events.append((norm, component))
        logging.info(f"Fetched {len(events)} events from ICS source")
        return events


class LocalSource(BaseSource):
    """Reads from a Calendar.type == "local" calendar's own .ics file — see
    api/sync/local_store.py. Lets a local calendar (also usable as a
    writable main_calendar) be aggregated as a source by another profile."""

    def __init__(self, calendar_id: str):
        self.calendar_id = calendar_id

    def fetch(self) -> list[tuple[NormalizedEvent, icalendar.Event]]:
        events = []
        for component in local_store.read_events(self.calendar_id):
            norm = NormalizedEvent(
                uid=str(component.get("UID")),
                summary=str(component.get("SUMMARY", "")),
                description=str(component.get("DESCRIPTION", "")),
                dtstart=component.decoded("DTSTART"),
                dtend=component.decoded("DTEND"),
            )
            events.append((norm, component))
        logging.info(
            f"Fetched {len(events)} events from local calendar {self.calendar_id}"
        )
        return events
