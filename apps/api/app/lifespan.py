"""Application lifespan context manager — startup and shutdown hooks."""
from contextlib import asynccontextmanager
from typing import AsyncIterator

import structlog
from fastapi import FastAPI

from app.database.session import engine

logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """
    Manage application-wide resources across startup and shutdown.

    Startup:
      - Verify database connectivity
      - Initialise Redis connection pool
      - Register OpenTelemetry / Sentry integrations

    Shutdown:
      - Dispose database engine pool
      - Close Redis connections
    """
    # ---- Startup ----
    logger.info("Starting HiristAI API...")

    # Verify DB reachability
    try:
        from app.database.health import check_db_health
        await check_db_health()
        logger.info("Database connection verified")
    except Exception as exc:
        logger.error("Database health check failed", error=str(exc))
        raise

    # Initialise Redis (lazy connect via redis-py's connection pool)
    try:
        from app.core.config import settings
        import redis.asyncio as aioredis  # type: ignore[import-untyped]

        redis_client = aioredis.from_url(
            settings.REDIS_URL,
            encoding="utf-8",
            decode_responses=True,
        )
        await redis_client.ping()
        app.state.redis = redis_client
        logger.info("Redis connection established", url=settings.REDIS_URL)
    except Exception as exc:
        logger.warning("Redis not available; some features will be degraded", error=str(exc))
        app.state.redis = None

    logger.info("HiristAI API started successfully")

    yield  # Application runs here

    # ---- Shutdown ----
    logger.info("Shutting down HiristAI API...")

    if getattr(app.state, "redis", None) is not None:
        await app.state.redis.aclose()
        logger.info("Redis connection closed")

    await engine.dispose()
    logger.info("Database engine disposed")

    logger.info("HiristAI API shutdown complete")
