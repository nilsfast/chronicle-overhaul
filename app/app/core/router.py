from fastapi import APIRouter
from app.app.core.health import router as health_router
from app.app.modules.calendar.router import calendar_router
from app.app.modules.task.router import task_router
from app.app.modules.profile.router import profile_router

api_router = APIRouter()

api_router.include_router(health_router)
api_router.include_router(profile_router, prefix="/profile", tags=["profile"])
api_router.include_router(calendar_router, prefix="/calendar", tags=["calendar"])
api_router.include_router(task_router, prefix="/task", tags=["task"])


