import datetime
import caldav
import icalendar
import logging
from api.sync import local_store
from api.sync.types import NormalizedEvent

CALDAV_TIMEOUT_SECONDS = 30


class CaldavTarget:
    def __init__(self, url, username, password):
        self.url = url
        self.username = username
        self.password = password
        self.client = caldav.DAVClient(
            url=url,
            username=username,
            password=password,
            timeout=CALDAV_TIMEOUT_SECONDS,
        )
        self.calendar = self.client.calendar(url=url)
        logging.info("Connected to CalDAV server")

    def build_index(self) -> dict[str, dict]:
        """
        UID → {href, source_id, event}

        `source_id` is the X-CHRONICLE-SOURCE tag captured here so callers
        don't need a second round-trip (event_by_url) to find out which
        source owns an event.
        """
        index = {}

        for event in self.calendar.events():
            uid = str(event.component.get("UID"))
            dtstart = event.component["dtstart"].dt
            dtend = event.component["dtend"].dt
            index[uid] = {
                "href": event.url,
                "source_id": str(event.component.get("X-CHRONICLE-SOURCE", "")),
                "event": NormalizedEvent(
                    uid=uid,
                    summary=str(event.component.get("summary", "")),
                    description=str(event.component.get("description", "")),
                    dtstart=dtstart,
                    dtend=dtend,
                ),
            }
        logging.info(f"Built index with {len(index)} events from CalDAV")
        return index

    def create(self, raw_ical: icalendar.Event):
        logging.info(f"Creating event UID={raw_ical.get('UID')}")
        self.calendar.add_event(raw_ical.to_ical())

    def update(self, href: str, event: NormalizedEvent):
        logging.info(f"Updating event UID={event.uid} at href={href}")
        ev = self.calendar.event_by_url(href)
        ev.data = self._update_event_component(ev.component, event)
        ev.save()

    def update_raw(self, href: str, raw_ical: icalendar.Event):
        logging.info(f"Updating event UID={raw_ical.get('UID')} at href={href}")
        ev = self.calendar.event_by_url(href)
        ev.component = raw_ical
        ev.save()

    def delete(self, href: str):
        logging.info(f"Deleting event at href={href}")
        ev = self.calendar.event_by_url(href)
        ev.delete()

    def _update_event_component(
        self, component: icalendar.Event, event: NormalizedEvent
    ):
        component["SUMMARY"] = event.summary
        component["DESCRIPTION"] = event.description
        component["DTSTART"] = event.dtstart
        component["DTEND"] = event.dtend
        return component

    def get_events_between(
        self,
        start: datetime.datetime,
        end: datetime.datetime,
    ):
        return self.calendar.date_search(start, end)

    def clear_task_events(self):
        events = self.calendar.events()
        for event in events:
            if event.component.get("X-CHRONICLE-TASK"):
                logging.info(
                    f"Deleting existing scheduled event: {event.component.get('summary')}"
                )
                event.delete()


def _as_aware_datetime(value: datetime.date | datetime.datetime) -> datetime.datetime:
    if isinstance(value, datetime.datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=datetime.timezone.utc)
        return value
    return datetime.datetime.combine(
        value, datetime.time.min, tzinfo=datetime.timezone.utc
    )


class _LocalEventHandle:
    """Mimics the slice of the caldav library's Event wrapper that
    api.sync.scheduler relies on (`.component`, `.delete()`) so
    `update_schedule` works unmodified against either backend."""

    def __init__(self, component: icalendar.Event, target: "LocalTarget"):
        self.component = component
        self._target = target

    def delete(self) -> None:
        self._target.delete(str(self.component.get("UID")))


class LocalTarget:
    """Writable target backed by a local .ics file instead of a remote
    CalDAV server — see Calendar.type == "local" and api/sync/local_store.py.
    Implements the same interface as CaldavTarget (the subset api.sync.engine
    and api.sync.scheduler actually use) so callers don't need to know which
    backend they're talking to.
    """

    def __init__(self, calendar_id: str):
        self.calendar_id = calendar_id

    def build_index(self) -> dict[str, dict]:
        index = {}
        for component in local_store.read_events(self.calendar_id):
            uid = str(component.get("UID"))
            index[uid] = {
                "href": uid,
                "source_id": str(component.get("X-CHRONICLE-SOURCE", "")),
                "event": NormalizedEvent(
                    uid=uid,
                    summary=str(component.get("summary", "")),
                    description=str(component.get("description", "")),
                    dtstart=component.decoded("DTSTART"),
                    dtend=component.decoded("DTEND"),
                ),
            }
        logging.info(f"Built index with {len(index)} events from local calendar")
        return index

    def create(self, raw_ical: icalendar.Event) -> None:
        logging.info(f"Creating event UID={raw_ical.get('UID')}")
        with local_store.mutate_events(self.calendar_id) as events:
            events.append(raw_ical)

    def update_raw(self, href: str, raw_ical: icalendar.Event) -> None:
        logging.info(f"Updating event UID={raw_ical.get('UID')} at href={href}")
        with local_store.mutate_events(self.calendar_id) as events:
            for i, component in enumerate(events):
                if str(component.get("UID")) == href:
                    events[i] = raw_ical
                    break
            else:
                events.append(raw_ical)

    def delete(self, href: str) -> None:
        logging.info(f"Deleting event at href={href}")
        with local_store.mutate_events(self.calendar_id) as events:
            events[:] = [c for c in events if str(c.get("UID")) != href]

    def get_events_between(
        self, start: datetime.datetime, end: datetime.datetime
    ) -> list[_LocalEventHandle]:
        return [
            _LocalEventHandle(component, self)
            for component in local_store.read_events(self.calendar_id)
            if _as_aware_datetime(component.decoded("DTEND")) > start
            and _as_aware_datetime(component.decoded("DTSTART")) < end
        ]

    def clear_task_events(self) -> None:
        with local_store.mutate_events(self.calendar_id) as events:
            remaining = []
            for component in events:
                if component.get("X-CHRONICLE-TASK"):
                    logging.info(
                        f"Deleting existing scheduled event: {component.get('summary')}"
                    )
                else:
                    remaining.append(component)
            events[:] = remaining
