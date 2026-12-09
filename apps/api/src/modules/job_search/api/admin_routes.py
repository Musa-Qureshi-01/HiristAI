"""FastAPI routes for job search, detail, source registry, and verification."""

from __future__ import annotations

import json
import logging
import re
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from hiristai_database.job_models import Job, JobSource
from sqlalchemy import asc, select

from src.modules.user.auth import claims

from .. import run_source_discovery, verify_job_availability
from ..discovery.company_execution import run_manual_discovery
from ..security import UnsafeUrlError, validate_outbound_url
from .schemas import (
    DiscoveryRunView,
    JobSourceCreate,
    JobSourceView,
)

logger = logging.getLogger("uvicorn.error.job_search.audit")


class OperatorAuditRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def audited(request: Request):
            status = 500
            try:
                response = await handler(request)
                status = response.status_code
                return response
            except HTTPException as exc:
                status = exc.status_code
                raise
            except RequestValidationError:
                status = 422
                raise
            finally:
                actor = getattr(request.state, "job_search_operator", None)
                if actor is not None:
                    logger.info("%s", json.dumps({
                        "event": "job_search.operator_action",
                        "actor": actor,
                        "action": self.name,
                        "target": getattr(request.state, "job_search_target", "sources"),
                        "request_id": request.headers.get("x-request-id", "")[:128] or str(uuid4()),
                        "http_status": status,
                        "outcome": getattr(request.state, "job_search_outcome", None),
                    }))

        return audited


router = APIRouter(route_class=OperatorAuditRoute)


def require_admin(request: Request, token: Annotated[dict, Depends(claims)]) -> dict:
    """Restrict source configuration and operational endpoints to authorized admins."""
    subject = token.get("sub")
    session = token.get("sid")
    if (
        token.get("scope") == ["admin:jobs"]
        and isinstance(subject, str)
        and re.fullmatch(r"user_[A-Za-z0-9]+", subject)
        and isinstance(session, str)
        and session.strip()
    ):
        request.state.job_search_operator = subject
        return token
    raise HTTPException(403, "Administrator authorization is required.")


Admin = Annotated[dict, Depends(require_admin)]


@router.get("/sources", response_model=list[JobSourceView])
def list_sources(request: Request, admin: Admin):
    """List configured job discovery sources and circuit-breaker health."""
    del admin
    with request.app.state.sessions.begin() as db:
        sources = db.scalars(select(JobSource).order_by(asc(JobSource.name))).all()
        return [
            JobSourceView(
                id=s.id,
                name=s.name,
                provider_type=s.provider_type,
                board_token_or_url=s.board_token_or_url,
                region=s.region,
                enabled=s.enabled,
                rate_limit_rpm=s.rate_limit_rpm,
                health_status=s.health_status,
                consecutive_failures=s.consecutive_failures,
                last_success_at=s.last_success_at,
                last_error=s.last_error,
            )
            for s in sources
        ]


@router.post("/sources", response_model=JobSourceView, status_code=201)
def create_source(request: Request, payload: JobSourceCreate, admin: Admin):
    """Register a permitted job source (admin-only, SSRF-validated if URL)."""
    del admin
    if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*://", payload.board_token_or_url.strip()):
        try:
            validate_outbound_url(payload.board_token_or_url)
        except UnsafeUrlError as exc:
            raise HTTPException(422, str(exc)) from exc

    with request.app.state.sessions.begin() as db:
        existing = db.scalar(select(JobSource).where(JobSource.name == payload.name))
        if existing is not None:
            raise HTTPException(409, "A job source with this name already exists.")
        source = JobSource(
            name=payload.name,
            provider_type=payload.provider_type,
            board_token_or_url=payload.board_token_or_url,
            region=payload.region,
            rate_limit_rpm=payload.rate_limit_rpm,
            enabled=payload.enabled,
            config=payload.config,
        )
        db.add(source)
        db.flush()
        request.state.job_search_target = str(source.id)
        return JobSourceView(
            id=source.id,
            name=source.name,
            provider_type=source.provider_type,
            board_token_or_url=source.board_token_or_url,
            region=source.region,
            enabled=source.enabled,
            rate_limit_rpm=source.rate_limit_rpm,
            health_status=source.health_status,
            consecutive_failures=source.consecutive_failures,
            last_success_at=source.last_success_at,
            last_error=source.last_error,
        )


@router.post("/sources/{source_id}/discover", response_model=DiscoveryRunView)
def trigger_source_discovery(request: Request, source_id: UUID, admin: Admin):
    """Run synchronous discovery for a source (admin-only)."""
    del admin
    request.state.job_search_target = str(source_id)
    run = run_manual_discovery(request.app.state.sessions, source_id, run_source_discovery)
    if run is None:
        raise HTTPException(404, "Job source not found.")
    request.state.job_search_outcome = run.status
    return DiscoveryRunView.model_validate(run, from_attributes=True)


@router.post("/jobs/{job_id}/verify")
def verify_job_endpoint(request: Request, job_id: UUID, admin: Admin):
    """Trigger availability verification for a specific job (admin-only)."""
    del admin
    request.state.job_search_target = str(job_id)
    with request.app.state.sessions.begin() as db:
        job = db.get(Job, job_id)
        if job is None:
            raise HTTPException(404, "Job not found.")
        log = verify_job_availability(db, job)
        request.state.job_search_outcome = log.outcome
        return {
            "job_id": str(job.id),
            "status": job.status,
            "verification_status": job.verification_status,
            "outcome": log.outcome,
            "http_status": log.http_status,
        }
