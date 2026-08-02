from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from api.db.models import Calendar
from api.calendars.schemas import CalendarRead, CalendarCreate
from api.core.auth import verify_api_key, auth_responses
from api.db.session import get_db

calendar_router = APIRouter(
    dependencies=[Depends(verify_api_key)],
    responses=auth_responses,
)


@calendar_router.get(
    "", response_model=list[CalendarRead], operation_id="list_calendars"
)
async def list_calendars(
    db: Session = Depends(get_db),
):
    """Retrieve all calendars."""

    calendars = db.query(Calendar).all()

    return calendars


@calendar_router.post(
    "", response_model=CalendarRead, status_code=201, operation_id="create_calendar"
)
async def create_calendar(
    calendar_data: CalendarCreate,
    db: Session = Depends(get_db),
):
    """Create a new calendar."""

    calendar = Calendar(
        type=calendar_data.type,
        url=calendar_data.url,
        username=calendar_data.username,
        password=calendar_data.password,
    )

    db.add(calendar)
    db.commit()
    db.refresh(calendar)

    return calendar


@calendar_router.delete(
    "/{calendar_id}", status_code=204, operation_id="delete_calendar"
)
async def delete_calendar(
    calendar_id: str,
    db: Session = Depends(get_db),
):
    """Delete a calendar by ID."""

    calendar = db.query(Calendar).filter(Calendar.id == calendar_id).first()

    if not calendar:
        raise HTTPException(status_code=404, detail="Calendar not found")

    db.delete(calendar)
    db.commit()


@calendar_router.get(
    "/{calendar_id}", response_model=CalendarRead, operation_id="get_calendar"
)
async def get_calendar(
    calendar_id: str,
    db: Session = Depends(get_db),
):
    """Retrieve a calendar by ID."""

    calendar = db.query(Calendar).filter(Calendar.id == calendar_id).first()

    if not calendar:
        raise HTTPException(status_code=404, detail="Calendar not found")

    return calendar


@calendar_router.put(
    "/{calendar_id}", response_model=CalendarRead, operation_id="update_calendar"
)
async def update_calendar(
    calendar_id: str,
    calendar_data: CalendarCreate,
    db: Session = Depends(get_db),
):
    """Update a calendar by ID."""

    calendar = db.query(Calendar).filter(Calendar.id == calendar_id).first()

    if not calendar:
        raise HTTPException(status_code=404, detail="Calendar not found")

    calendar.type = calendar_data.type
    calendar.url = calendar_data.url
    calendar.username = calendar_data.username
    calendar.password = calendar_data.password

    db.commit()
    db.refresh(calendar)

    return calendar
