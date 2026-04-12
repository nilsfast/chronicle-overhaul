from fastapi import FastAPI
from app.api.router import api_router
from app.api.auth import router as auth_router

app = FastAPI(title="Chronicle API")

app.include_router(api_router, prefix="/api")
app.include_router(auth_router)