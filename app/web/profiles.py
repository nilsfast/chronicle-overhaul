from fastapi import APIRouter, Depends, Request
from fastapi.params import Form
from fastapi.responses import Response
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session, joinedload

from api.core.auth import get_current_user_cookie
from api.db.session import get_db
from api.models.models import Calendar, CalendarProfile

router = APIRouter()
templates = Jinja2Templates(directory="web/templates")


def _get_owned_profile(profile_id: str, user, db: Session) -> CalendarProfile | None:
    return (
        db.query(CalendarProfile)
        .filter(CalendarProfile.id == profile_id, CalendarProfile.user_id == user.id)
        .first()
    )


def _user_calendars(user, db: Session):
    return db.query(Calendar).filter(Calendar.owner_id == user.id).all()


@router.get("/manage-profiles")
def manage_profiles_page(
    request: Request,
    user=Depends(get_current_user_cookie),
    db: Session = Depends(get_db),
):
    profiles = (
        db.query(CalendarProfile)
        .options(joinedload(CalendarProfile.main_calendar))
        .filter(CalendarProfile.user_id == user.id)
        .all()
    )
    return templates.TemplateResponse(
        request,
        "manage_profiles.html",
        {"profiles": profiles, "calendars": _user_calendars(user, db)},
    )


@router.post("/profiles")
def create_profile(
    request: Request,
    name: str = Form(...),
    main_calendar_id: str = Form(...),
    user=Depends(get_current_user_cookie),
    db: Session = Depends(get_db),
):
    profile = CalendarProfile(
        user_id=user.id, name=name, main_calendar_id=main_calendar_id
    )
    db.add(profile)
    db.commit()

    profiles = (
        db.query(CalendarProfile)
        .options(joinedload(CalendarProfile.main_calendar))
        .filter(CalendarProfile.user_id == user.id)
        .all()
    )
    return templates.TemplateResponse(
        request, "partials/profile_list.html", {"profiles": profiles}
    )


@router.get("/profiles/{profile_id}/row")
def profile_row(
    request: Request,
    profile_id: str,
    user=Depends(get_current_user_cookie),
    db: Session = Depends(get_db),
):
    profile = _get_owned_profile(profile_id, user, db)
    if not profile:
        return templates.TemplateResponse(request, "404.html", status_code=404)
    return templates.TemplateResponse(
        request, "partials/profile_row.html", {"profile": profile}
    )


@router.get("/profiles/{profile_id}/edit")
def edit_profile_row(
    request: Request,
    profile_id: str,
    user=Depends(get_current_user_cookie),
    db: Session = Depends(get_db),
):
    profile = _get_owned_profile(profile_id, user, db)
    if not profile:
        return templates.TemplateResponse(request, "404.html", status_code=404)
    return templates.TemplateResponse(
        request,
        "partials/profile_row_edit.html",
        {"profile": profile, "calendars": _user_calendars(user, db)},
    )


@router.put("/profiles/{profile_id}")
def update_profile(
    request: Request,
    profile_id: str,
    name: str = Form(...),
    main_calendar_id: str = Form(...),
    user=Depends(get_current_user_cookie),
    db: Session = Depends(get_db),
):
    profile = _get_owned_profile(profile_id, user, db)
    if not profile:
        return templates.TemplateResponse(request, "404.html", status_code=404)
    profile.name = name
    profile.main_calendar_id = main_calendar_id
    db.commit()
    db.refresh(profile)
    return templates.TemplateResponse(
        request, "partials/profile_row.html", {"profile": profile}
    )


@router.delete("/profiles/{profile_id}")
def delete_profile(
    profile_id: str,
    user=Depends(get_current_user_cookie),
    db: Session = Depends(get_db),
):
    profile = _get_owned_profile(profile_id, user, db)
    if profile:
        db.delete(profile)
        db.commit()
    return Response(status_code=200)
