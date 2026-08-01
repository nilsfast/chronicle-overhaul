from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Cookie
from fastapi.security import OAuth2PasswordBearer
from jwt.exceptions import InvalidTokenError
from pwdlib import PasswordHash

from api.core.config import settings
from api.db.session import get_db
from api.schemas import TokenData, User
from api.models import User as UserModel

SECRET_KEY = settings.SECRET_KEY
ALGORITHM = settings.ACCESS_TOKEN_ALGORITHM

password_hash = PasswordHash.recommended()
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="api/token")

# For mitigating timing attacks
DUMMY_HASH = password_hash.hash("dummypassword")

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


def verify_password(plain_password, hashed_password):
    return password_hash.verify(plain_password, hashed_password)


def get_password_hash(password):
    return password_hash.hash(password)


def get_user(db: Session, email: str):
    user = db.query(UserModel).filter(UserModel.email == email).first()
    if user:
        return user
    return None


def authenticate_user(db, email: str, password: str):
    user = get_user(db, email)
    if not user:
        # Mitigate timing attacks
        verify_password(password, DUMMY_HASH)
        return False
    if not verify_password(password, user.password_hash):
        return False
    return user


def create_access_token(data: dict, expires_delta: timedelta | None = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=15)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


def _verify_token(token, db) -> User:
    credentials_exception = HTTPException(
        status_code=401,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email = payload.get("sub")
        if email is None:
            raise credentials_exception
        token_data = TokenData(email=email)
    except InvalidTokenError:
        raise credentials_exception
    user = get_user(db, email=token_data.email)
    if user is None:
        raise credentials_exception
    return user


async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)], db: Session = Depends(get_db)
) -> User:
    return _verify_token(token, db)


async def get_current_active_user(
    current_user: Annotated[User, Depends(get_current_user)],
):
    # if current_user.disabled:
    #     raise HTTPException(status_code=400, detail="Inactive user")
    return current_user


async def get_current_user_cookie(
    token: str = Cookie(None), db: Session = Depends(get_db)
) -> User:
    if not token:
        raise HTTPException(status_code=303, headers={"Location": "/login"})
    try:
        return _verify_token(token, db)
    except HTTPException:
        raise HTTPException(status_code=303, headers={"Location": "/login"})
