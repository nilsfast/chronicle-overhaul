from fastapi import FastAPI
from api.core.router import api_router
from web.router import router as web_router
from web.auth import router as web_auth_router
from web.calendars import router as web_calendars_router
from web.profiles import router as web_profiles_router
from fastapi.staticfiles import StaticFiles

app = FastAPI(title="Chronicle API")

app.include_router(api_router, prefix="/api")
app.include_router(web_router)
app.include_router(web_auth_router)
app.include_router(web_calendars_router)
app.include_router(web_profiles_router)
app.mount("/static", StaticFiles(directory="static"), name="static")
