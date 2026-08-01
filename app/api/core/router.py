from fastapi import APIRouter
from api.core.health import router as health_router
from api.modules.auth.router import router as auth_router
from api.modules.calendar.router import calendar_router
from api.modules.task.router import task_router
from api.services.profile.router import profile_router

api_router = APIRouter()

api_router.include_router(health_router)
api_router.include_router(auth_router, tags=["auth"])
api_router.include_router(profile_router, prefix="/profile", tags=["profile"])
api_router.include_router(calendar_router, prefix="/calendar", tags=["calendar"])
api_router.include_router(task_router, prefix="/task", tags=["task"])
