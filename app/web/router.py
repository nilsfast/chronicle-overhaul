from fastapi import APIRouter, Depends, Request
from fastapi.params import Form
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from api.db.session import get_db
from api.core.auth import get_current_user_cookie
from api.services.profile.service import ProfileService
from api.models.models import Task
from pydantic import BaseModel

templates = Jinja2Templates(directory="web/templates")
router = APIRouter()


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
