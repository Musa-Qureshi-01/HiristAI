"""Celery application factory for HiristAI workers."""
from celery import Celery
from app.config import WorkerSettings

settings = WorkerSettings()

celery_app = Celery(
    "hiristai",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=[
        "app.tasks.discovery.tasks",
        "app.tasks.ai.tasks",
        "app.tasks.resume.tasks",
        "app.tasks.browser.tasks",
        "app.tasks.notifications.tasks",
        "app.tasks.analytics.tasks",
    ],
)

celery_app.config_from_object("app.config", namespace="CELERY")
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_soft_time_limit=300,
    task_time_limit=600,
)
