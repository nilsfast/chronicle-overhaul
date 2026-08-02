import secrets

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from api.core.config import settings

auth_responses = {
    401: {
        "description": "Unauthorized",
        "content": {
            "application/json": {
                "example": {"detail": "Could not validate credentials"}
            }
        },
    }
}

# `auto_error=False` so a missing header also falls through to the 401 below
# (with the same body/detail as a wrong key), instead of HTTPBearer's default
# 403 "Not authenticated" — auth_responses above only documents 401.
_bearer_scheme = HTTPBearer(auto_error=False)


def verify_api_key(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> None:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None or not secrets.compare_digest(
        credentials.credentials, settings.API_KEY
    ):
        raise credentials_exception
