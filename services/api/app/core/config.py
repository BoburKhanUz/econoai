"""Application settings, read from environment variables (see repository .env.example)."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = Field(default="local", description="local | test | server")
    log_level: str = "INFO"
    database_url: str = Field(
        default="postgresql+psycopg://econoai:econoai@localhost:5432/econoai",
        description="SQLAlchemy URL; psycopg 3 driver",
    )
    worker_poll_seconds: float = 1.0
    worker_stale_job_seconds: int = 600
    worker_heartbeat_fresh_seconds: int = 30


@lru_cache
def get_settings() -> Settings:
    return Settings()
