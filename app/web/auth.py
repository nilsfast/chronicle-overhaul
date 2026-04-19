from datetime import timedelta

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from api.core.auth import authenticate_user, create_access_token, get_password_hash
from api.db.session import get_db
from api.models import User as UserModel

router = APIRouter()
templates = Jinja2Templates(directory="web/templates")

ACCESS_TOKEN_EXPIRE_HOURS = 8


@router.get("/login")
def login_page(request: Request):
    return templates.TemplateResponse(request, "login.html")


@router.get("/register")
def register_page(request: Request):
    return templates.TemplateResponse(request, "register.html")


@router.post("/login")
def login(
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    user = authenticate_user(db, username, password)
    if not user:
        return HTMLResponse(
            '<p class="form-error">Invalid email or password.</p>',
        )
    token = create_access_token(
        {"sub": user.email}, timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)
    )
    resp = Response(status_code=204)
    resp.set_cookie("token", token, httponly=True, samesite="lax")
    resp.headers["HX-Redirect"] = "/dashboard"
    return resp


@router.post("/register")
def register(
    email: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    email = email.lower().strip()
    if db.query(UserModel).filter(UserModel.email == email).first():
        return HTMLResponse(
            '<p class="form-error">An account with this email already exists.</p>',
            status_code=409,
        )
    user = UserModel(email=email, password_hash=get_password_hash(password))
    db.add(user)
    db.commit()
    token = create_access_token(
        {"sub": user.email}, timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)
    )
    resp = Response(status_code=204)
    resp.set_cookie("token", token, httponly=True, samesite="lax")
    resp.headers["HX-Redirect"] = "/dashboard"
    return resp


@router.get("/logout")
def logout():
    resp = RedirectResponse("/login", status_code=303)
    resp.delete_cookie("token")
    return resp
