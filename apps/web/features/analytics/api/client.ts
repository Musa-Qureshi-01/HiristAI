export type AnalyticsWindow = "7d" | "30d" | "90d" | "all";

export type AnalyticsFilterParams = {
  window?: AnalyticsWindow;
  source?: string;
  employer?: string;
  role?: string;
  outcome_stage?: string;
};

export type MetricValue = {
  value: number | null;
  numerator: number | null;
  denominator: number | null;
  insufficient_data: boolean;
  note: string;
};

export type AnalyticsOverviewResponse = {
  metric_version: string;
  window_label: string;
  generated_at: string;
  total_tracked_applications: number;
  verified_hirist_submissions: number;
  external_applications: number;
  uncertain_submissions_excluded: number;
  awaiting_response: number;
  under_review: number;
  shortlisted: number;
  with_assessments: number;
  with_interviews: number;
  offers: number;
  accepted_offers: number;
  rejections: number;
  withdrawals: number;
  response_rate: MetricValue;
  interview_rate: MetricValue;
  offer_rate: MetricValue;
  mailbox_sync_coverage_note: string;
};

export type FunnelStageItem = {
  stage: string;
  label: string;
  count: number;
  conversion_from_applied_pct: number | null;
};

export type ApplicationFunnelResponse = {
  metric_version: string;
  window_label: string;
  total_cohort: number;
  stages: FunnelStageItem[];
  note: string;
};

export type ActivityBucket = {
  date: string;
  applications: number;
  responses: number;
  interviews: number;
};

export type ApplicationActivityResponse = {
  window_label: string;
  buckets: ActivityBucket[];
};

export type ResponseStatisticsResponse = {
  window_label: string;
  substantive_responses: number;
  automated_acknowledgements: number;
  avg_hours_to_first_response: number | null;
  median_hours_to_first_response: number | null;
  distribution_buckets: Record<string, number>;
  category_counts: Record<string, number>;
  sync_limitation_note: string;
};

export type DimensionPerformanceItem = {
  dimension_value: string;
  applications: number;
  responses: number;
  interviews: number;
  offers: number;
  response_rate_pct: number | null;
  interview_rate_pct: number | null;
  insufficient_sample: boolean;
};

export type DimensionPerformanceResponse = {
  dimension: string;
  window_label: string;
  min_sample_size: number;
  items: DimensionPerformanceItem[];
};

export type ResumePerformanceItem = {
  resume_version_id: string;
  resume_title: string;
  version_number: number;
  applications_count: number;
  responses_count: number;
  interviews_count: number;
  offers_count: number;
  response_rate_pct: number | null;
  ats_alignment_score: number | null;
  parseability_score: number | null;
  insufficient_sample: boolean;
};

export type ResumePerformanceResponse = {
  window_label: string;
  items: ResumePerformanceItem[];
};

export type SkillInsightItem = {
  skill: string;
  demand_count: number;
  supported_by_candidate: boolean;
  gap_count: number;
};

export type SkillInsightsResponse = {
  jobs_sampled: number;
  top_requested_skills: SkillInsightItem[];
  recurring_gaps: SkillInsightItem[];
  limitation_note: string;
};

export type CareerInsightCard = {
  category: string;
  finding: string;
  metric_reference: string;
  observation_period: string;
  sample_size: number;
  limitation: string;
  suggested_action: string;
  action_url: string;
};

export type CareerInsightsResponse = {
  generated_at: string;
  ai_generated: boolean;
  model_used: string;
  provider_status: string;
  insights: CareerInsightCard[];
};

export type UnifiedDashboardOverview = {
  generated_at: string;
  recent_applications: Array<{
    id: string;
    job_title: string;
    employer_name: string;
    status: string;
    outcome_stage: string;
    updated_at: string;
  }>;
  approvals_pending_count: number;
  unread_notifications_count: number;
  upcoming_interviews: Array<{
    id: string;
    title: string;
    round_type: string;
    scheduled_at: string | null;
    status: string;
  }>;
  pending_assessments: Array<{
    id: string;
    title: string;
    due_at: string | null;
    status: string;
  }>;
  due_followups_count: number;
  recent_job_alerts_count: number;
  recommendations_count: number;
  integration_health: Array<{
    provider: string;
    status: string;
    last_synced_at: string | null;
  }>;
  sync_warnings: string[];
  career_summary: {
    total_30d_applications?: number;
    response_rate_pct?: number | null;
    interviews_30d?: number;
    offers_30d?: number;
    insufficient_data?: boolean;
  };
};

function gatewayUrl(path: string, params?: AnalyticsFilterParams) {
  const base = process.env.NEXT_PUBLIC_GATEWAY_URL || "http://localhost:4000";
  const u = new URL(path, base);
  if (params?.window) u.searchParams.set("window", params.window);
  if (params?.source) u.searchParams.set("source", params.source);
  if (params?.employer) u.searchParams.set("employer", params.employer);
  if (params?.role) u.searchParams.set("role", params.role);
  if (params?.outcome_stage) u.searchParams.set("outcome_stage", params.outcome_stage);
  return u.href;
}

export const analyticsOverviewUrl = (p?: AnalyticsFilterParams) =>
  gatewayUrl("/api/v1/analytics/analytics/overview", p);
export const applicationFunnelUrl = (p?: AnalyticsFilterParams) =>
  gatewayUrl("/api/v1/analytics/analytics/application-funnel", p);
export const applicationActivityUrl = (p?: AnalyticsFilterParams) =>
  gatewayUrl("/api/v1/analytics/analytics/application-activity", p);
export const responseStatisticsUrl = (p?: AnalyticsFilterParams) =>
  gatewayUrl("/api/v1/analytics/analytics/response-statistics", p);
export const sourcePerformanceUrl = (p?: AnalyticsFilterParams) =>
  gatewayUrl("/api/v1/analytics/analytics/source-performance", p);
export const rolePerformanceUrl = (p?: AnalyticsFilterParams) =>
  gatewayUrl("/api/v1/analytics/analytics/role-performance", p);
export const employerPerformanceUrl = (p?: AnalyticsFilterParams) =>
  gatewayUrl("/api/v1/analytics/analytics/employer-performance", p);
export const resumePerformanceUrl = (p?: AnalyticsFilterParams) =>
  gatewayUrl("/api/v1/analytics/analytics/resume-performance", p);
export const skillInsightsUrl = () =>
  gatewayUrl("/api/v1/analytics/analytics/skill-insights");
export const careerInsightsUrl = (p?: AnalyticsFilterParams) =>
  gatewayUrl("/api/v1/analytics/analytics/career-insights", p);
export const careerInsightsRefreshUrl = (p?: AnalyticsFilterParams) =>
  gatewayUrl("/api/v1/analytics/analytics/career-insights/refresh", p);
export const analyticsExportUrl = (
  exportType: "applications" | "sources" | "resumes",
  p?: AnalyticsFilterParams,
) => {
  const u = new URL(gatewayUrl("/api/v1/analytics/analytics/export", p));
  u.searchParams.set("export_type", exportType);
  return u.href;
};
export const unifiedDashboardOverviewUrl = () =>
  gatewayUrl("/api/v1/dashboard/dashboard/overview");
