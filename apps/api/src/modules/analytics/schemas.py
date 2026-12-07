"""Pydantic schemas for Career Analytics & Unified Dashboard (TASK-09D)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class MetricValue(BaseModel):
    value: float | int | None = None
    numerator: int | None = None
    denominator: int | None = None
    insufficient_data: bool = False
    note: str = ""


class AnalyticsOverviewResponse(BaseModel):
    metric_version: str
    window_label: str
    generated_at: datetime
    total_tracked_applications: int
    verified_hirist_submissions: int
    external_applications: int
    uncertain_submissions_excluded: int
    awaiting_response: int
    under_review: int
    shortlisted: int
    with_assessments: int
    with_interviews: int
    offers: int
    accepted_offers: int
    rejections: int
    withdrawals: int
    response_rate: MetricValue
    interview_rate: MetricValue
    offer_rate: MetricValue
    mailbox_sync_coverage_note: str = ""


class FunnelStageItem(BaseModel):
    stage: str
    label: str
    count: int
    conversion_from_applied_pct: float | None = None


class ApplicationFunnelResponse(BaseModel):
    metric_version: str
    window_label: str
    total_cohort: int
    stages: list[FunnelStageItem]
    note: str = ""


class ActivityBucket(BaseModel):
    date: str
    applications: int
    responses: int
    interviews: int


class ApplicationActivityResponse(BaseModel):
    window_label: str
    buckets: list[ActivityBucket]


class ResponseStatisticsResponse(BaseModel):
    window_label: str
    substantive_responses: int
    automated_acknowledgements: int
    avg_hours_to_first_response: float | None = None
    median_hours_to_first_response: float | None = None
    distribution_buckets: dict[str, int] = Field(default_factory=dict)
    category_counts: dict[str, int] = Field(default_factory=dict)
    sync_limitation_note: str = ""


class DimensionPerformanceItem(BaseModel):
    dimension_value: str
    applications: int
    responses: int
    interviews: int
    offers: int
    response_rate_pct: float | None = None
    interview_rate_pct: float | None = None
    insufficient_sample: bool = False


class DimensionPerformanceResponse(BaseModel):
    dimension: str
    window_label: str
    min_sample_size: int
    items: list[DimensionPerformanceItem]


class ResumePerformanceItem(BaseModel):
    resume_version_id: UUID
    resume_title: str
    version_number: int
    applications_count: int
    responses_count: int
    interviews_count: int
    offers_count: int
    response_rate_pct: float | None = None
    ats_alignment_score: float | None = None
    parseability_score: float | None = None
    insufficient_sample: bool = False


class ResumePerformanceResponse(BaseModel):
    window_label: str
    items: list[ResumePerformanceItem]


class SkillInsightItem(BaseModel):
    skill: str
    demand_count: int
    supported_by_candidate: bool
    gap_count: int


class SkillInsightsResponse(BaseModel):
    jobs_sampled: int
    top_requested_skills: list[SkillInsightItem]
    recurring_gaps: list[SkillInsightItem]
    limitation_note: str


class CareerInsightCard(BaseModel):
    category: str
    finding: str
    metric_reference: str
    observation_period: str
    sample_size: int
    limitation: str
    suggested_action: str
    action_url: str


class CareerInsightsResponse(BaseModel):
    generated_at: datetime
    ai_generated: bool
    model_used: str
    provider_status: str
    insights: list[CareerInsightCard]


class UnifiedDashboardOverview(BaseModel):
    generated_at: datetime
    recent_applications: list[dict]
    approvals_pending_count: int
    unread_notifications_count: int
    upcoming_interviews: list[dict]
    pending_assessments: list[dict]
    due_followups_count: int
    recent_job_alerts_count: int
    recommendations_count: int
    integration_health: list[dict]
    sync_warnings: list[str]
    career_summary: dict
