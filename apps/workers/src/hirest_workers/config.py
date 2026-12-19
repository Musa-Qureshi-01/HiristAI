"""Environment-backed configuration for Celery workers and Redis."""

from __future__ import annotations

from collections.abc import Mapping
from urllib.parse import parse_qs, urlsplit

from hiristai_database.config import database_url, service_url
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def validate_resume_settings(settings: Mapping[str, str], *, reads_storage: bool) -> None:
    required_keys = ("DATABASE_URL",)
    if reads_storage:
        required_keys += (
            "RESUME_BUCKET",
            "AWS_ENDPOINT_URL_S3",
            "AWS_REGION",
            "AWS_ACCESS_KEY_ID",
            "AWS_SECRET_ACCESS_KEY",
        )
    missing = [key for key in required_keys if not settings.get(key, "").strip()]
    if missing:
        raise RuntimeError("Missing résumé worker settings: " + ", ".join(missing))
    database_url(settings)
    if reads_storage:
        service_url(settings, "AWS_ENDPOINT_URL_S3")


class WorkerConfig(BaseSettings):
    """Redis broker/backend and Celery execution settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    redis_broker_url: str = Field(default="redis://127.0.0.1:6379/0", alias="REDIS_BROKER_URL")
    redis_result_backend: str = Field(
        default="redis://127.0.0.1:6379/1", alias="REDIS_RESULT_BACKEND"
    )

    task_soft_time_limit: int = Field(default=120, ge=10, alias="CELERY_TASK_SOFT_TIME_LIMIT")
    task_time_limit: int = Field(default=180, ge=20, alias="CELERY_TASK_TIME_LIMIT")
    worker_concurrency: int = Field(default=4, ge=1, alias="CELERY_WORKER_CONCURRENCY")
    company_dispatch_enabled: bool = Field(default=False, alias="JOB_SEARCH_COMPANY_DISPATCH_ENABLED")
    company_collection_enabled: bool = Field(default=False, alias="JOB_SEARCH_COMPANY_COLLECTION_ENABLED")
    remote_feed_offline_pilot_enabled: bool = Field(default=False, alias="REMOTE_FEED_OFFLINE_PILOT_ENABLED")
    remote_feed_collection_enabled: bool = Field(default=False, alias="REMOTE_FEED_COLLECTION_ENABLED")
    remote_feed_publication_enabled: bool = Field(default=False, alias="REMOTE_FEED_PUBLICATION_ENABLED")
    jobspy_enabled: bool = Field(default=False, alias="JOBSPY_ENABLED")
    jobspy_publication_enabled: bool = Field(default=False, alias="JOBSPY_PUBLICATION_ENABLED")
    jobspy_proxy: str | None = Field(default=None, alias="JOBSPY_PROXY")
    jobspy_boards: str = Field(default="naukri,indeed,linkedin", alias="JOBSPY_BOARDS")
    jobspy_publish_boards: str = Field(default="naukri,indeed", alias="JOBSPY_PUBLISH_BOARDS")
    jobspy_employer_hosts: str = Field(default="", alias="JOBSPY_EMPLOYER_HOSTS")
    jobspy_glassdoor_feed_url: str | None = Field(default=None, alias="JOBSPY_GLASSDOOR_FEED_URL", repr=False)
    jobspy_bayt_feed_url: str | None = Field(default=None, alias="JOBSPY_BAYT_FEED_URL", repr=False)
    jobspy_hours_old: int = Field(default=72, ge=1, le=720, alias="JOBSPY_HOURS_OLD")

    @field_validator("redis_broker_url", "redis_result_backend")
    @classmethod
    def validate_redis_url(cls, value: str) -> str:
        try:
            endpoint = urlsplit(value)
            host = endpoint.hostname
            _ = endpoint.port
        except ValueError:
            raise ValueError("Set a valid Redis endpoint.") from None

        if endpoint.scheme not in {"redis", "rediss"} or not host:
            raise ValueError("Set a valid Redis endpoint.")
        local = host in {"localhost", "127.0.0.1", "::1"}
        if endpoint.scheme == "redis" and local:
            return value.replace("localhost", "127.0.0.1", 1) if host == "localhost" else value
        if endpoint.scheme != "rediss" or (not local and not endpoint.password):
            raise ValueError("Shared Redis requires a rediss URL with a password.")
        options = parse_qs(endpoint.query, keep_blank_values=True)
        if options.get("ssl_cert_reqs") != ["required"] or options.get(
            "ssl_check_hostname", ["true"]
        ) != ["true"]:
            raise ValueError("Redis TLS requires certificate and hostname verification.")
        return value

    @field_validator("jobspy_proxy")
    @classmethod
    def validate_jobspy_proxy(cls, value: str | None) -> str | None:
        if not value:
            return None
        try:
            endpoint = urlsplit(value)
        except ValueError:
            raise ValueError("Set a valid JobSpy proxy URL.") from None
        if endpoint.scheme not in {"http", "https"} or not endpoint.hostname:
            raise ValueError("Set a valid JobSpy proxy URL.")
        return value
