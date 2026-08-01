from dotenv import find_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str = "Chronicle API"
    API_STR: str = "/api"
    WORKER_BROKER_URL: str = ""
    DATABASE_URL: str = ""
    SECRET_KEY: str
    ACCESS_TOKEN_ALGORITHM: str = "HS256"

    # `find_dotenv()` walks up from the current working directory to locate
    # `.env`, so settings load correctly no matter where a process (uvicorn,
    # celery, alembic, a one-off script) is launched from. `.env` is shared
    # with the postgres/rabbitmq containers (compose.yaml `env_file:`), so
    # it carries vars (POSTGRES_USER, RABBITMQ_DEFAULT_USER, ...) this app
    # doesn't declare fields for — ignore rather than reject those.
    model_config = SettingsConfigDict(env_file=find_dotenv(), extra="ignore")


settings = Settings()
