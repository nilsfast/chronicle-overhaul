from fastapi import FastAPI
from app.app.core.router import api_router
from app.app.modules.auth.router import router as auth_router

app = FastAPI(title="Chronicle API")

app.include_router(api_router, prefix="/api")
app.include_router(auth_router)
