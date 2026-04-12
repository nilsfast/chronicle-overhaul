from fastapi import APIRouter
from app.api.health import router as health_router
from app.api.calendar import calendar_router
from app.api.task import task_router
from app.api.profile import profile_router

api_router = APIRouter()

api_router.include_router(health_router)
api_router.include_router(profile_router, prefix="/profile", tags=["profile"])
api_router.include_router(calendar_router, prefix="/calendar", tags=["calendar"])
api_router.include_router(task_router, prefix="/task", tags=["task"])


