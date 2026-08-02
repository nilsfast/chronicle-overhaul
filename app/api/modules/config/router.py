from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from api.core.auth import verify_api_key, auth_responses
from api.core.config import settings
from api.db.session import get_db
from api.services.config_loader.loader import apply_config_file
from api.services.config_loader.reconciler import ConfigError

config_router = APIRouter(
    dependencies=[Depends(verify_api_key)],
    responses=auth_responses,
)


@config_router.post("/reload", operation_id="reload_config")
def reload_config(db: Session = Depends(get_db)):
    """Re-read CONFIG_PATH and reconcile calendars/profiles/sources/rules to
    match it. This is how config-file changes take effect without a
    container restart."""
    try:
        applied = apply_config_file(db, settings.CONFIG_PATH)
    except ConfigError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    if not applied:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No config file found at {settings.CONFIG_PATH}",
        )
    return {"status": "reloaded"}
