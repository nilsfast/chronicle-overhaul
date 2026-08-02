from fastapi import APIRouter
from api.calendars.router import calendar_router
from api.config.router import config_router
from api.feed.router import feed_router
from api.tasks.router import task_router
from api.profiles.router import profile_router

api_router = APIRouter()


@api_router.get("/health", operation_id="health")
def health():
    return {"status": "ok"}


api_router.include_router(profile_router, prefix="/profile", tags=["profile"])
api_router.include_router(calendar_router, prefix="/calendar", tags=["calendar"])
api_router.include_router(task_router, prefix="/task", tags=["task"])
api_router.include_router(feed_router, prefix="/feed", tags=["feed"])
api_router.include_router(config_router, prefix="/config", tags=["config"])
