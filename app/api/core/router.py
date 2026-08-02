from fastapi import APIRouter
from api.core.health import router as health_router
from api.modules.calendar.router import calendar_router
from api.modules.config.router import config_router
from api.modules.feed.router import feed_router
from api.modules.task.router import task_router
from api.services.profile.router import profile_router

api_router = APIRouter()

api_router.include_router(health_router)
api_router.include_router(profile_router, prefix="/profile", tags=["profile"])
api_router.include_router(calendar_router, prefix="/calendar", tags=["calendar"])
api_router.include_router(task_router, prefix="/task", tags=["task"])
api_router.include_router(feed_router, prefix="/feed", tags=["feed"])
api_router.include_router(config_router, prefix="/config", tags=["config"])
