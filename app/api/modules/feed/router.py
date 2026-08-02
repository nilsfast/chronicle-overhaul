import datetime
import re

from fastapi import APIRouter, Depends, HTTPException, Response
from icalendar import Calendar as IcsCalendar, Event as IcsEvent
from sqlalchemy.orm import Session, joinedload

from api.db.session import get_db
from api.models import CalendarProfile as ProfileModel
from api.services.sync_service.events import fetch_profile_events

# No `verify_api_key` dependency on this router: the feed token in the URL
# path *is* the credential, same as any calendar-app "subscribe" link — the
# whole point is that a calendar client can poll it without an API key.
feed_router = APIRouter()

FEED_LOOKBACK = datetime.timedelta(days=30)
FEED_LOOKAHEAD = datetime.timedelta(days=180)


def _safe_ics_filename(name: str) -> str:
    # Only used for the cosmetic Content-Disposition filename — `name` is
    # arbitrary user input, so strip anything that could break the header's
    # quoted-string syntax or inject extra header fields.
    safe = re.sub(r"[^A-Za-z0-9 _-]", "", name).strip()
    return f"{safe or 'calendar'}.ics"


@feed_router.get("/{feed_token}.ics", operation_id="get_profile_feed")
def get_profile_feed(
    feed_token: str,
    db: Session = Depends(get_db),
):
    profile = (
        db.query(ProfileModel)
        .options(joinedload(ProfileModel.calendar_sources))
        .filter(ProfileModel.feed_token == feed_token)
        .first()
    )
    if not profile:
        raise HTTPException(status_code=404, detail="Feed not found")

    now = datetime.datetime.now(datetime.timezone.utc)
    items, _errors = fetch_profile_events(
        profile, now - FEED_LOOKBACK, now + FEED_LOOKAHEAD
    )

    calendar = IcsCalendar()
    calendar.add("prodid", "-//Chronicle//chronicle-cal//")
    calendar.add("version", "2.0")
    calendar.add("X-WR-CALNAME", profile.name)

    for item in items:
        event = item["event"]
        ics_event = IcsEvent()
        ics_event.add("uid", event.uid)
        ics_event.add("summary", event.summary)
        ics_event.add("description", event.description)
        ics_event.add("dtstart", event.dtstart)
        ics_event.add("dtend", event.dtend)
        calendar.add_component(ics_event)

    return Response(
        content=calendar.to_ical(),
        media_type="text/calendar",
        headers={
            "Content-Disposition": f'inline; filename="{_safe_ics_filename(profile.name)}"'
        },
    )
