import datetime
import caldav
import icalendar
import logging
from api.schemas.sync_service import NormalizedEvent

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
