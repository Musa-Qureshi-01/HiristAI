"""Application configuration via Pydantic Settings."""
from __future__ import annotations

from typing import Any

from pydantic import AnyHttpUrl, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # -------------------------------------------------------------------------
    # Application
    # -------------------------------------------------------------------------
    APP_NAME: str = "HiristAI"
    APP_ENV: str = "development"
    APP_VERSION: str = "0.1.0"
    APP_SECRET_KEY: str = "change-me-to-a-random-secret-min-32-chars"
    ALLOWED_HOSTS: list[str] = ["*"]

    # -------------------------------------------------------------------------
    # Database (PostgreSQL via asyncpg)
    # -------------------------------------------------------------------------
    DATABASE_URL: str = "postgresql+asyncpg://hiristai:password@localhost:5432/hiristai"
    DATABASE_POOL_SIZE: int = 10
    DATABASE_MAX_OVERFLOW: int = 20

    # -------------------------------------------------------------------------
    # Redis
    # -------------------------------------------------------------------------
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/2"

    # -------------------------------------------------------------------------
    # Authentication (Clerk)
    # -------------------------------------------------------------------------
    CLERK_SECRET_KEY: str = ""
    CLERK_PUBLISHABLE_KEY: str = ""

    # -------------------------------------------------------------------------
    # AI Providers
    # -------------------------------------------------------------------------
    OPENAI_API_KEY: str = ""
    GOOGLE_API_KEY: str = ""
    ANTHROPIC_API_KEY: str = ""

    # -------------------------------------------------------------------------
    # Object Storage (S3-compatible)
    # -------------------------------------------------------------------------
    S3_ENDPOINT: str = ""
    S3_BUCKET: str = "hiristai-uploads"
    S3_ACCESS_KEY: str = ""
    S3_SECRET_KEY: str = ""
    S3_REGION: str = "us-east-1"

    # -------------------------------------------------------------------------
    # Email (Resend)
    # -------------------------------------------------------------------------
    RESEND_API_KEY: str = ""
    EMAIL_FROM: str = "noreply@hiristai.com"

    # -------------------------------------------------------------------------
    # CORS
    # -------------------------------------------------------------------------
    CORS_ORIGINS: list[str] = [
        "http://localhost:3000",
        "http://localhost:3001",
        "https://hiristai.com",
        "https://app.hiristai.com",
    ]

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, v: Any) -> list[str]:
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(",")]
        return v

    # -------------------------------------------------------------------------
    # Observability
    # -------------------------------------------------------------------------
    LOG_LEVEL: str = "INFO"
    SENTRY_DSN: str = ""
    OTEL_EXPORTER_OTLP_ENDPOINT: str = ""


settings = Settings()
