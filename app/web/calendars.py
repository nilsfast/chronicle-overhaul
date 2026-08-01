from fastapi import APIRouter, Depends, Request
from fastapi.params import Form
from fastapi.responses import Response
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from api.core.auth import get_current_user_cookie
from api.db.session import get_db
from api.models.models import Calendar

router = APIRouter()
templates = Jinja2Templates(directory="web/templates")


@router.get("/calendars")
def calendars_page(
    request: Request,
    user=Depends(get_current_user_cookie),
    db: Session = Depends(get_db),
):
    calendars = db.query(Calendar).filter(Calendar.owner_id == user.id).all()
    return templates.TemplateResponse(
        request, "calendars.html", {"calendars": calendars}
    )


@router.post("/calendars")
def create_calendar(
    request: Request,
    type: str = Form(...),
    url: str = Form(...),
    username: str = Form(""),
    password: str = Form(""),
    user=Depends(get_current_user_cookie),
    db: Session = Depends(get_db),
):
    calendar = Calendar(
        type=type,
        url=url,
        username=username or None,
        password=password or None,
        owner_id=user.id,
    )
    db.add(calendar)
    db.commit()

    calendars = db.query(Calendar).filter(Calendar.owner_id == user.id).all()
    return templates.TemplateResponse(
        request, "partials/calendar_list.html", {"calendars": calendars}
    )


@router.delete("/calendars/{calendar_id}")
def delete_calendar(
    calendar_id: str,
    user=Depends(get_current_user_cookie),
    db: Session = Depends(get_db),
):
    calendar = (
        db.query(Calendar)
        .filter(Calendar.id == calendar_id, Calendar.owner_id == user.id)
        .first()
    )
    if calendar:
        db.delete(calendar)
        db.commit()
    return Response(status_code=200)
