"""Environment-backed configuration for Celery workers and Redis."""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class WorkerConfig(BaseSettings):
    """Redis broker/backend and Celery execution settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    redis_broker_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_BROKER_URL")
    redis_result_backend: str = Field(default="redis://localhost:6379/1", alias="REDIS_RESULT_BACKEND")

    task_soft_time_limit: int = Field(default=120, ge=10, alias="CELERY_TASK_SOFT_TIME_LIMIT")
    task_time_limit: int = Field(default=180, ge=20, alias="CELERY_TASK_TIME_LIMIT")
    worker_concurrency: int = Field(default=4, ge=1, alias="CELERY_WORKER_CONCURRENCY")
