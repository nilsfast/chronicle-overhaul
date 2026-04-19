from fastapi import FastAPI
from api.core.router import api_router
from api.modules.auth.router import router as auth_router

app = FastAPI(title="Chronicle API")

app.include_router(api_router, prefix="/api")
app.include_router(auth_router)
# app.include_router(web_router)
# app.include_router(web_auth_router)
# app.mount("/static", StaticFiles(directory="static"), name="static")
