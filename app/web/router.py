from datetime import date, datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, Request
from fastapi.params import Form
from fastapi.responses import HTMLResponse, Response
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from api.db.session import get_db
from api.core.auth import get_current_user_cookie
from api.services.profile.service import ProfileService
from api.services.profile.tasks import sync_profile
from api.services.sync_service.events import fetch_profile_events
from api.models.models import Task
from pydantic import BaseModel

WEEK = timedelta(days=7)


def _week_start(start: str | None) -> datetime:
    if start:
        try:
            return datetime.combine(
                date.fromisoformat(start), time.min, tzinfo=timezone.utc
            )
        except ValueError:
            pass
    today = datetime.now(timezone.utc).date()
    monday = today - timedelta(days=today.weekday())
    return datetime.combine(monday, time.min, tzinfo=timezone.utc)


def _format_event_range(dtstart, dtend) -> str:
    if isinstance(dtstart, datetime):
        day = dtstart.strftime("%a, %b %d")
        end_str = dtend.strftime("%H:%M") if isinstance(dtend, datetime) else ""
        return f"{day} · {dtstart.strftime('%H:%M')}–{end_str}"
    return f"{dtstart.strftime('%a, %b %d')} (all day)"


templates = Jinja2Templates(directory="web/templates")
router = APIRouter()


@router.get("/")
async def root(request: Request, user=Depends(get_current_user_cookie)):
    print(f"User: {user}")
    if user:
        return templates.TemplateResponse(
            request, "dashboard.html", {"request": request}
        )
    else:
        return templates.TemplateResponse(request, "login.html", {"request": request})


@router.get("/dashboard")
async def dashboard(
    request: Request,
    user=Depends(get_current_user_cookie),
    db: Session = Depends(get_db),
):
    profiles = ProfileService(db).list_profiles(user)
    return templates.TemplateResponse(request, "dashboard.html", {"profiles": profiles})


@router.get("/profiles/{profile_id}")
async def profile_detail(
    request: Request,
    profile_id: str,
    user=Depends(get_current_user_cookie),
    db: Session = Depends(get_db),
):
    profile = ProfileService(db).get_profile(profile_id, user)
    if not profile:
        return templates.TemplateResponse(request, "404.html", status_code=404)
    return templates.TemplateResponse(
        request, "profile_detail.html", {"profile": profile, "tasks": profile.tasks}
    )


@router.get("/profiles/{profile_id}/events")
def profile_events(
    request: Request,
    profile_id: str,
    start: str | None = None,
    user=Depends(get_current_user_cookie),
    db: Session = Depends(get_db),
):
    profile = ProfileService(db).get_profile(profile_id, user)
    if not profile:
        return templates.TemplateResponse(request, "404.html", status_code=404)

    range_start = _week_start(start)
    range_end = range_start + WEEK

    items, errors = fetch_profile_events(profile, range_start, range_end)
    view_events = [
        {
            "summary": item["event"].summary,
            "description": item["event"].description,
            "calendar_label": item["calendar_label"],
            "badge": item["badge"],
            "when": _format_event_range(item["event"].dtstart, item["event"].dtend),
        }
        for item in items
    ]

    return templates.TemplateResponse(
        request,
        "partials/event_list.html",
        {
            "profile_id": profile_id,
            "events": view_events,
            "errors": errors,
            "range_label": (
                f"{range_start.strftime('%b %d')} – "
                f"{(range_end - timedelta(days=1)).strftime('%b %d, %Y')}"
            ),
            "prev_start": (range_start - WEEK).date().isoformat(),
            "next_start": (range_start + WEEK).date().isoformat(),
            "today_start": _week_start(None).date().isoformat(),
        },
    )


@router.post("/profiles/{profile_id}/sync")
def sync_profile_now(
    request: Request,
    profile_id: str,
    user=Depends(get_current_user_cookie),
    db: Session = Depends(get_db),
):
    profile = ProfileService(db).get_profile(profile_id, user)
    if not profile:
        return templates.TemplateResponse(request, "404.html", status_code=404)
    sync_profile.delay(profile.model_dump())
    return templates.TemplateResponse(
        request, "partials/sync_status.html", {"queued": True}
    )


# HTMX endpoints
@router.get("/profiles/{profile_id}/tasks")
def html_tasks(
    request: Request,
    profile_id: str,
    user=Depends(get_current_user_cookie),
    db: Session = Depends(get_db),
):
    profile = ProfileService(db).get_profile(profile_id, user)
    return templates.TemplateResponse(
        request, "partials/task_list.html", {"tasks": profile.tasks}
    )


class TaskCreate(BaseModel):
    title: str
    description: str


@router.post("/profiles/{profile_id}/tasks")
def add_task(
    request: Request,
    profile_id: str,
    task: TaskCreate = Form(),
    user=Depends(get_current_user_cookie),
    db: Session = Depends(get_db),
):
    profile = ProfileService(db).get_profile(profile_id, user)
    new_task = Task(
        title=task.title, description=task.description, profile_id=profile.id
    )
    db.add(new_task)
    db.commit()

    profile = ProfileService(db).get_profile(profile_id, user)
    return templates.TemplateResponse(
        request, "partials/task_list.html", {"tasks": profile.tasks}
    )


def _get_owned_task(task_id: str, user, db: Session) -> Task | None:
    return (
        db.query(Task)
        .filter(Task.id == task_id, Task.profile.has(user_id=user.id))
        .first()
    )


@router.put("/tasks/{task_id}/toggle")
def toggle_task(
    request: Request,
    task_id: str,
    user=Depends(get_current_user_cookie),
    db: Session = Depends(get_db),
):
    task = _get_owned_task(task_id, user, db)
    if not task:
        return templates.TemplateResponse(request, "404.html", status_code=404)
    task.completed = not task.completed
    db.commit()
    return templates.TemplateResponse(
        request, "partials/task_item.html", {"task": task}
    )


@router.delete("/tasks/{task_id}")
def delete_task(
    task_id: str,
    user=Depends(get_current_user_cookie),
    db: Session = Depends(get_db),
):
    task = _get_owned_task(task_id, user, db)
    if task:
        db.delete(task)
        db.commit()
    return Response(status_code=200)


@router.get("/tasks/{task_id}/edit")
def edit_task_page(
    request: Request,
    task_id: str,
    user=Depends(get_current_user_cookie),
    db: Session = Depends(get_db),
):
    task = _get_owned_task(task_id, user, db)
    if not task:
        return templates.TemplateResponse(request, "404.html", status_code=404)
    return templates.TemplateResponse(request, "edit_task.html", {"task": task})


@router.put("/tasks/{task_id}")
def update_task(
    task_id: str,
    title: str = Form(...),
    description: str = Form(""),
    priority: int = Form(3),
    duration: int = Form(30),
    due_date: str = Form(""),
    user=Depends(get_current_user_cookie),
    db: Session = Depends(get_db),
):
    task = _get_owned_task(task_id, user, db)
    if not task:
        return HTMLResponse(
            '<p class="form-error">Task not found.</p>', status_code=404
        )
    task.title = title
    task.description = description or None
    task.priority = priority
    task.duration = duration
    task.due_date = datetime.fromisoformat(due_date) if due_date else None
    db.commit()

    resp = Response(status_code=204)
    resp.headers["HX-Redirect"] = f"/profiles/{task.profile_id}"
    return resp
