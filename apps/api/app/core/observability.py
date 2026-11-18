"""OpenTelemetry and Sentry observability setup."""
from __future__ import annotations

import structlog

from app.core.config import settings

logger = structlog.get_logger(__name__)


def configure_sentry() -> None:
    """Initialise Sentry SDK if a DSN is configured."""
    if not settings.SENTRY_DSN:
        logger.debug("Sentry DSN not configured; skipping Sentry initialisation")
        return

    import sentry_sdk  # type: ignore[import-untyped]
    from sentry_sdk.integrations.fastapi import FastApiIntegration  # type: ignore[import-untyped]
    from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration  # type: ignore[import-untyped]

    sentry_sdk.init(
        dsn=settings.SENTRY_DSN,
        environment=settings.APP_ENV,
        release=f"hiristai-api@{settings.APP_VERSION}",
        integrations=[
            FastApiIntegration(),
            SqlalchemyIntegration(),
        ],
        traces_sample_rate=0.1,
        profiles_sample_rate=0.05,
    )
    logger.info("Sentry initialised", dsn=settings.SENTRY_DSN[:20] + "...")


def configure_otel() -> None:
    """Initialise OpenTelemetry tracing if an OTLP endpoint is configured."""
    if not settings.OTEL_EXPORTER_OTLP_ENDPOINT:
        logger.debug("OTLP endpoint not configured; skipping OTel initialisation")
        return

    from opentelemetry import trace  # type: ignore[import-untyped]
    from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter  # type: ignore[import-untyped]
    from opentelemetry.sdk.resources import SERVICE_NAME, Resource  # type: ignore[import-untyped]
    from opentelemetry.sdk.trace import TracerProvider  # type: ignore[import-untyped]
    from opentelemetry.sdk.trace.export import BatchSpanProcessor  # type: ignore[import-untyped]

    resource = Resource(attributes={SERVICE_NAME: "hiristai-api"})
    provider = TracerProvider(resource=resource)
    exporter = OTLPSpanExporter(endpoint=settings.OTEL_EXPORTER_OTLP_ENDPOINT)
    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)

    logger.info(
        "OpenTelemetry tracing configured",
        endpoint=settings.OTEL_EXPORTER_OTLP_ENDPOINT,
    )


def configure_observability() -> None:
    """Run all observability initialisers."""
    configure_sentry()
    configure_otel()
