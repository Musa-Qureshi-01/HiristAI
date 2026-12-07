"""FastAPI routers for Career Analytics & Unified Dashboard (TASK-09D)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query, Request, Response
from src.modules.user.auth import User

from .application import analytics_service as svc
from .schemas import (
    AnalyticsOverviewResponse,
    ApplicationActivityResponse,
    ApplicationFunnelResponse,
    CareerInsightsResponse,
    DimensionPerformanceResponse,
    ResponseStatisticsResponse,
    ResumePerformanceResponse,
    SkillInsightsResponse,
    UnifiedDashboardOverview,
)

router = APIRouter(prefix="/analytics", tags=["analytics"])
dashboard_router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/overview", response_model=AnalyticsOverviewResponse)
def overview(
    request: Request,
    user: User,
    window: str = "30d",
    start_date: Annotated[datetime | None, Query()] = None,
    end_date: Annotated[datetime | None, Query()] = None,
    source: Annotated[str | None, Query()] = None,
    employer: Annotated[str | None, Query()] = None,
    role: Annotated[str | None, Query()] = None,
    outcome_stage: Annotated[str | None, Query()] = None,
) -> AnalyticsOverviewResponse:
    with request.app.state.sessions.begin() as db:
        return svc.get_analytics_overview(
            db,
            user.user_id,
            window=window,
            start_date=start_date,
            end_date=end_date,
            source=source,
            employer=employer,
            role=role,
            outcome_stage=outcome_stage,
        )


@router.get("/application-funnel", response_model=ApplicationFunnelResponse)
def application_funnel(
    request: Request,
    user: User,
    window: str = "30d",
    start_date: Annotated[datetime | None, Query()] = None,
    end_date: Annotated[datetime | None, Query()] = None,
) -> ApplicationFunnelResponse:
    with request.app.state.sessions.begin() as db:
        return svc.get_application_funnel(
            db, user.user_id, window=window, start_date=start_date, end_date=end_date
        )


@router.get("/application-activity", response_model=ApplicationActivityResponse)
def application_activity(
    request: Request,
    user: User,
    window: str = "30d",
    start_date: Annotated[datetime | None, Query()] = None,
    end_date: Annotated[datetime | None, Query()] = None,
) -> ApplicationActivityResponse:
    with request.app.state.sessions.begin() as db:
        return svc.get_application_activity(
            db, user.user_id, window=window, start_date=start_date, end_date=end_date
        )


@router.get("/response-statistics", response_model=ResponseStatisticsResponse)
def response_statistics(request: Request, user: User, window: str = "30d") -> ResponseStatisticsResponse:
    with request.app.state.sessions.begin() as db:
        return svc.get_response_statistics(db, user.user_id, window=window)


@router.get("/source-performance", response_model=DimensionPerformanceResponse)
def source_performance(request: Request, user: User, window: str = "30d") -> DimensionPerformanceResponse:
    with request.app.state.sessions.begin() as db:
        return svc.get_dimension_performance(db, user.user_id, dimension="source", window=window)


@router.get("/role-performance", response_model=DimensionPerformanceResponse)
def role_performance(request: Request, user: User, window: str = "30d") -> DimensionPerformanceResponse:
    with request.app.state.sessions.begin() as db:
        return svc.get_dimension_performance(db, user.user_id, dimension="role", window=window)


@router.get("/employer-performance", response_model=DimensionPerformanceResponse)
def employer_performance(request: Request, user: User, window: str = "30d") -> DimensionPerformanceResponse:
    with request.app.state.sessions.begin() as db:
        return svc.get_dimension_performance(db, user.user_id, dimension="employer", window=window)


@router.get("/resume-performance", response_model=ResumePerformanceResponse)
def resume_performance(request: Request, user: User, window: str = "all") -> ResumePerformanceResponse:
    with request.app.state.sessions.begin() as db:
        return svc.get_resume_performance(db, user.user_id, window=window)


@router.get("/skill-insights", response_model=SkillInsightsResponse)
def skill_insights(request: Request, user: User) -> SkillInsightsResponse:
    with request.app.state.sessions.begin() as db:
        return svc.get_skill_insights(db, user.user_id)


@router.get("/career-insights", response_model=CareerInsightsResponse)
def career_insights(request: Request, user: User, window: str = "30d") -> CareerInsightsResponse:
    with request.app.state.sessions.begin() as db:
        return svc.get_career_insights(db, user.user_id, window=window, force_refresh=False)


@router.post("/career-insights/refresh", response_model=CareerInsightsResponse)
def refresh_career_insights(request: Request, user: User, window: str = "30d") -> CareerInsightsResponse:
    with request.app.state.sessions.begin() as db:
        return svc.get_career_insights(db, user.user_id, window=window, force_refresh=True)


@router.get("/export")
def export_csv(
    request: Request,
    user: User,
    export_type: str = "applications",
    window: str = "30d",
) -> Response:
    with request.app.state.sessions.begin() as db:
        filename, data = svc.export_analytics_csv(
            db, user.user_id, export_type=export_type, window=window
        )
    return Response(
        content=data,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@dashboard_router.get("/overview", response_model=UnifiedDashboardOverview)
def unified_dashboard_overview(request: Request, user: User) -> UnifiedDashboardOverview:
    with request.app.state.sessions.begin() as db:
        return svc.get_dashboard_overview(db, user.user_id)
