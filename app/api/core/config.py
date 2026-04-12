from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    PROJECT_NAME: str = "Chronicle API"
    API_STR: str = "/api"
    WORKER_BROKER_URL: str = ""
    DATABASE_URL: str = ""

    class Config:
        env_file = ".env"


settings = Settings()
