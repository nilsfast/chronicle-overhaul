import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from api.core.config import settings
from api.core.router import api_router
from api.db.session import SessionLocal
from api.services.config_loader.loader import apply_config_file
from api.services.config_loader.reconciler import ConfigError


@asynccontextmanager
async def lifespan(app: FastAPI):
    db = SessionLocal()
    try:
        apply_config_file(db, settings.CONFIG_PATH)
    except ConfigError as exc:
        # Don't crash the whole service over a bad config file — log it and
        # keep serving whatever state already exists; fix via the file and
        # POST /api/config/reload (which does surface the error).
        logging.error(f"Failed to apply {settings.CONFIG_PATH} on startup: {exc}")
    finally:
        db.close()
    yield


app = FastAPI(title="Chronicle API", lifespan=lifespan)

app.include_router(api_router, prefix="/api")


def main() -> None:
    """`chronicle-api` entry point — dev server with auto-reload."""
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
