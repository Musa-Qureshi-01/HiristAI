"""Worker configuration via Pydantic Settings."""
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class WorkerSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Celery / Redis
    CELERY_BROKER_URL: str = Field(
        default="redis://localhost:6379/1",
        description="Celery broker URL (Redis recommended)",
    )
    CELERY_RESULT_BACKEND: str = Field(
        default="redis://localhost:6379/2",
        description="Celery result backend URL",
    )
    REDIS_URL: str = Field(
        default="redis://localhost:6379/0",
        description="General Redis URL for caching / locks",
    )

    # Database
    DATABASE_URL: str = Field(
        default="postgresql+asyncpg://hiristai:password@localhost:5432/hiristai",
        description="Async PostgreSQL connection URL",
    )

    # Internal services
    API_BASE_URL: str = Field(
        default="http://localhost:8000",
        description="Base URL of the HiristAI API service",
    )
    BROWSER_AUTOMATION_URL: str = Field(
        default="http://localhost:8001",
        description="Base URL of the browser-automation service",
    )

    # Observability
    LOG_LEVEL: str = Field(default="INFO", description="Python log level")
    SENTRY_DSN: str = Field(default="", description="Sentry DSN for error tracking")

    # OpenTelemetry
    OTEL_EXPORTER_OTLP_ENDPOINT: str = Field(
        default="http://localhost:4317",
        description="OTLP gRPC endpoint for traces/metrics",
    )


# Module-level singleton consumed by celery_app.config_from_object
settings = WorkerSettings()
