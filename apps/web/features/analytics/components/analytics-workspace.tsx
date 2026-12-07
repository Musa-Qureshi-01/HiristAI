"use client";

import { useAuth } from "@clerk/nextjs";
import {
  AlertCircle,
  BarChart3,
  Download,
  RefreshCw,
  Sparkles,
} from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  analyticsExportUrl,
  analyticsOverviewUrl,
  applicationActivityUrl,
  applicationFunnelUrl,
  careerInsightsRefreshUrl,
  careerInsightsUrl,
  employerPerformanceUrl,
  responseStatisticsUrl,
  resumePerformanceUrl,
  rolePerformanceUrl,
  skillInsightsUrl,
  sourcePerformanceUrl,
  type AnalyticsFilterParams,
  type AnalyticsOverviewResponse,
  type AnalyticsWindow,
  type ApplicationActivityResponse,
  type ApplicationFunnelResponse,
  type CareerInsightsResponse,
  type DimensionPerformanceResponse,
  type ResponseStatisticsResponse,
  type ResumePerformanceResponse,
  type SkillInsightsResponse,
} from "../api/client";
import { EChartBox } from "../charts/echart-box";

type TabId = "overview" | "applications" | "sources" | "resumes" | "skills";

const TABS: Array<{ id: TabId; label: string }> = [
  { id: "overview", label: "Overview" },
  { id: "applications", label: "Applications" },
  { id: "sources", label: "Sources & Roles" },
  { id: "resumes", label: "Resume Performance" },
  { id: "skills", label: "Skills & Career Insights" },
];

const WINDOWS: Array<{ id: AnalyticsWindow; label: string }> = [
  { id: "7d", label: "7 days" },
  { id: "30d", label: "30 days" },
  { id: "90d", label: "90 days" },
  { id: "all", label: "All time" },
];

function formatRate(metric: {
  value: number | null;
  insufficient_data: boolean;
  numerator: number | null;
  denominator: number | null;
}) {
  if (metric.value === null || metric.denominator === 0) return "—";
  const pct = `${metric.value.toFixed(1)}%`;
  if (metric.insufficient_data) return `${pct} (small sample)`;
  return pct;
}

export function AnalyticsWorkspace() {
  const { getToken } = useAuth();
  const [tab, setTab] = useState<TabId>("overview");
  const [windowVal, setWindowVal] = useState<AnalyticsWindow>("30d");
  const [sourceFilter, setSourceFilter] = useState("");
  const [employerFilter, setEmployerFilter] = useState("");
  const [roleFilter, setRoleFilter] = useState("");
  const [outcomeFilter, setOutcomeFilter] = useState("");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [refreshingInsights, setRefreshingInsights] = useState(false);

  const [overview, setOverview] = useState<AnalyticsOverviewResponse | null>(null);
  const [funnel, setFunnel] = useState<ApplicationFunnelResponse | null>(null);
  const [activity, setActivity] = useState<ApplicationActivityResponse | null>(null);
  const [responses, setResponses] = useState<ResponseStatisticsResponse | null>(null);
  const [sources, setSources] = useState<DimensionPerformanceResponse | null>(null);
  const [roles, setRoles] = useState<DimensionPerformanceResponse | null>(null);
  const [employers, setEmployers] = useState<DimensionPerformanceResponse | null>(null);
  const [resumes, setResumes] = useState<ResumePerformanceResponse | null>(null);
  const [skills, setSkills] = useState<SkillInsightsResponse | null>(null);
  const [insights, setInsights] = useState<CareerInsightsResponse | null>(null);

  const filters: AnalyticsFilterParams = useMemo(
    () => ({
      window: windowVal,
      source: sourceFilter.trim() || undefined,
      employer: employerFilter.trim() || undefined,
      role: roleFilter.trim() || undefined,
      outcome_stage: outcomeFilter || undefined,
    }),
    [windowVal, sourceFilter, employerFilter, roleFilter, outcomeFilter],
  );

  const fetchAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const token = await getToken();
      if (!token) throw new Error("Sign in required.");
      const headers = { Authorization: `Bearer ${token}` };

      const [
        ovRes,
        fnRes,
        actRes,
        rspRes,
        srcRes,
        rolRes,
        empRes,
        rsmRes,
        sklRes,
        insRes,
      ] = await Promise.all([
        fetch(analyticsOverviewUrl(filters), { headers, cache: "no-store" }),
        fetch(applicationFunnelUrl(filters), { headers, cache: "no-store" }),
        fetch(applicationActivityUrl(filters), { headers, cache: "no-store" }),
        fetch(responseStatisticsUrl(filters), { headers, cache: "no-store" }),
        fetch(sourcePerformanceUrl(filters), { headers, cache: "no-store" }),
        fetch(rolePerformanceUrl(filters), { headers, cache: "no-store" }),
        fetch(employerPerformanceUrl(filters), { headers, cache: "no-store" }),
        fetch(resumePerformanceUrl(filters), { headers, cache: "no-store" }),
        fetch(skillInsightsUrl(), { headers, cache: "no-store" }),
        fetch(careerInsightsUrl(filters), { headers, cache: "no-store" }),
      ]);

      if (!ovRes.ok) {
        throw new Error(`Analytics request failed (${ovRes.status}).`);
      }

      const [
        ovData,
        fnData,
        actData,
        rspData,
        srcData,
        rolData,
        empData,
        rsmData,
        sklData,
        insData,
      ] = await Promise.all([
        ovRes.json(),
        fnRes.ok ? fnRes.json() : null,
        actRes.ok ? actRes.json() : null,
        rspRes.ok ? rspRes.json() : null,
        srcRes.ok ? srcRes.json() : null,
        rolRes.ok ? rolRes.json() : null,
        empRes.ok ? empRes.json() : null,
        rsmRes.ok ? rsmRes.json() : null,
        sklRes.ok ? sklRes.json() : null,
        insRes.ok ? insRes.json() : null,
      ]);

      setOverview(ovData);
      setFunnel(fnData);
      setActivity(actData);
      setResponses(rspData);
      setSources(srcData);
      setRoles(rolData);
      setEmployers(empData);
      setResumes(rsmData);
      setSkills(sklData);
      setInsights(insData);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load career analytics.");
    } finally {
      setLoading(false);
    }
  }, [filters, getToken]);

  useEffect(() => {
    void fetchAll();
  }, [fetchAll]);

  const handleRefreshInsights = async () => {
    setRefreshingInsights(true);
    try {
      const token = await getToken();
      if (!token) return;
      const res = await fetch(careerInsightsRefreshUrl(filters), {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.ok) {
        setInsights(await res.json());
      }
    } finally {
      setRefreshingInsights(false);
    }
  };

  const handleExport = async (exportType: "applications" | "sources" | "resumes") => {
    const token = await getToken();
    if (!token) return;
    const res = await fetch(analyticsExportUrl(exportType, filters), {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!res.ok) return;
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `hirist_${exportType}_${windowVal}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const activityChartOption = useMemo(() => {
    const buckets = activity?.buckets ?? [];
    return {
      tooltip: { trigger: "axis" },
      legend: { data: ["Applications", "Responses", "Interviews"], bottom: 0 },
      grid: { left: 36, right: 16, top: 18, bottom: 42 },
      xAxis: { type: "category", data: buckets.map((b) => b.date) },
      yAxis: { type: "value", minInterval: 1 },
      series: [
        {
          name: "Applications",
          type: "line",
          smooth: true,
          color: "#28030F",
          data: buckets.map((b) => b.applications),
        },
        {
          name: "Responses",
          type: "line",
          smooth: true,
          color: "#8B264B",
          data: buckets.map((b) => b.responses),
        },
        {
          name: "Interviews",
          type: "line",
          smooth: true,
          color: "#C49316",
          data: buckets.map((b) => b.interviews),
        },
      ],
    };
  }, [activity]);

  const funnelChartOption = useMemo(() => {
    const stages = funnel?.stages ?? [];
    return {
      tooltip: { trigger: "item" },
      series: [
        {
          type: "funnel",
          left: "10%",
          width: "80%",
          top: 12,
          bottom: 12,
          sort: "none",
          label: { show: true, formatter: "{b}: {c}" },
          color: ["#28030F", "#531328", "#7A1F3D", "#A03B5A", "#C49316", "#2E6F40"],
          data: stages.map((s) => ({ name: s.label, value: s.count })),
        },
      ],
    };
  }, [funnel]);

  const sourceChartOption = useMemo(() => {
    const items = (sources?.items ?? []).slice(0, 8);
    return {
      tooltip: { trigger: "axis" },
      legend: { data: ["Applications", "Responses", "Interviews"], bottom: 0 },
      grid: { left: 48, right: 16, top: 18, bottom: 42 },
      xAxis: { type: "category", data: items.map((i) => i.dimension_value) },
      yAxis: { type: "value", minInterval: 1 },
      series: [
        { name: "Applications", type: "bar", color: "#28030F", data: items.map((i) => i.applications) },
        { name: "Responses", type: "bar", color: "#8B264B", data: items.map((i) => i.responses) },
        { name: "Interviews", type: "bar", color: "#C49316", data: items.map((i) => i.interviews) },
      ],
    };
  }, [sources]);

  const responseTimingOption = useMemo(() => {
    const buckets = responses?.distribution_buckets ?? {};
    const labels = Object.keys(buckets);
    return {
      tooltip: { trigger: "axis" },
      grid: { left: 40, right: 16, top: 18, bottom: 28 },
      xAxis: { type: "category", data: labels },
      yAxis: { type: "value", minInterval: 1 },
      series: [
        {
          name: "Responses",
          type: "bar",
          color: "#28030F",
          data: labels.map((k) => buckets[k] ?? 0),
        },
      ],
    };
  }, [responses]);

  const resumeChartOption = useMemo(() => {
    const items = (resumes?.items ?? []).slice(0, 8);
    return {
      tooltip: { trigger: "axis" },
      legend: { data: ["Applications", "Responses", "Interviews"], bottom: 0 },
      grid: { left: 40, right: 16, top: 18, bottom: 42 },
      xAxis: {
        type: "category",
        data: items.map((i) => `${i.resume_title} v${i.version_number}`),
      },
      yAxis: { type: "value", minInterval: 1 },
      series: [
        { name: "Applications", type: "bar", color: "#28030F", data: items.map((i) => i.applications_count) },
        { name: "Responses", type: "bar", color: "#8B264B", data: items.map((i) => i.responses_count) },
        { name: "Interviews", type: "bar", color: "#C49316", data: items.map((i) => i.interviews_count) },
      ],
    };
  }, [resumes]);

  const skillDemandOption = useMemo(() => {
    const items = (skills?.top_requested_skills ?? []).slice(0, 10);
    return {
      tooltip: { trigger: "axis" },
      grid: { left: 110, right: 20, top: 12, bottom: 24 },
      xAxis: { type: "value", minInterval: 1 },
      yAxis: {
        type: "category",
        data: [...items].reverse().map((i) => i.skill),
      },
      series: [
        {
          name: "Job demand",
          type: "bar",
          data: [...items].reverse().map((i) => ({
            value: i.demand_count,
            itemStyle: { color: i.supported_by_candidate ? "#28030F" : "#C49316" },
          })),
        },
      ],
    };
  }, [skills]);

  return (
    <main className="space-y-6 pb-16">
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-border pb-5">
        <div>
          <p className="text-xs font-medium uppercase tracking-wider text-muted-foreground">
            Career Intelligence
          </p>
          <h1 className="heading-sub mt-1">Career Analytics</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Evidence-backed conversion metrics across your tracked applications, employer responses, resume versions, and skill coverage.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => void handleExport("applications")}
          >
            <Download className="mr-1.5 h-3.5 w-3.5" />
            Export Applications CSV
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => void handleExport("sources")}
          >
            <Download className="mr-1.5 h-3.5 w-3.5" />
            Export Sources CSV
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => void handleExport("resumes")}
          >
            <Download className="mr-1.5 h-3.5 w-3.5" />
            Export Resumes CSV
          </Button>
        </div>
      </div>

      {/* Filters Bar */}
      <section
        aria-label="Analytics filters"
        className="flex flex-wrap items-end gap-3 rounded-xl border border-border bg-card p-4"
      >
        <div className="flex flex-wrap gap-1.5">
          {WINDOWS.map((w) => (
            <button
              key={w.id}
              type="button"
              onClick={() => setWindowVal(w.id)}
              className={
                windowVal === w.id
                  ? "rounded-lg bg-primary px-3 py-1.5 text-xs font-semibold text-primary-foreground"
                  : "rounded-lg border border-border px-3 py-1.5 text-xs text-muted-foreground hover:text-foreground"
              }
            >
              {w.label}
            </button>
          ))}
        </div>

        <input
          type="text"
          value={sourceFilter}
          onChange={(e) => setSourceFilter(e.target.value)}
          placeholder="Filter source (e.g. greenhouse)"
          aria-label="Filter by source"
          className="h-8 rounded-md border border-border bg-background px-2.5 text-xs"
        />
        <input
          type="text"
          value={employerFilter}
          onChange={(e) => setEmployerFilter(e.target.value)}
          placeholder="Filter employer"
          aria-label="Filter by employer"
          className="h-8 rounded-md border border-border bg-background px-2.5 text-xs"
        />
        <input
          type="text"
          value={roleFilter}
          onChange={(e) => setRoleFilter(e.target.value)}
          placeholder="Filter role title"
          aria-label="Filter by role"
          className="h-8 rounded-md border border-border bg-background px-2.5 text-xs"
        />
        <select
          value={outcomeFilter}
          onChange={(e) => setOutcomeFilter(e.target.value)}
          aria-label="Filter by outcome stage"
          className="h-8 rounded-md border border-border bg-background px-2.5 text-xs"
        >
          <option value="">All outcome stages</option>
          <option value="APPLIED">Applied</option>
          <option value="UNDER_REVIEW">Under Review</option>
          <option value="SHORTLISTED">Shortlisted</option>
          <option value="ASSESSMENT">Assessment</option>
          <option value="INTERVIEW">Interview</option>
          <option value="OFFER">Offer</option>
          <option value="REJECTED">Rejected</option>
        </select>
      </section>

      {/* Sub-tabs */}
      <div className="flex flex-wrap gap-2 border-b border-border pb-2" role="tablist">
        {TABS.map((t) => (
          <button
            key={t.id}
            role="tab"
            type="button"
            aria-selected={tab === t.id}
            onClick={() => setTab(t.id)}
            className={
              tab === t.id
                ? "rounded-lg bg-primary px-3.5 py-2 text-xs font-semibold text-primary-foreground"
                : "rounded-lg px-3.5 py-2 text-xs font-medium text-muted-foreground hover:text-foreground"
            }
          >
            {t.label}
          </button>
        ))}
      </div>

      {error && (
        <div role="alert" className="flex items-center gap-2 rounded-xl border border-destructive/40 bg-destructive/10 p-4 text-sm">
          <AlertCircle className="h-4 w-4" />
          <span>{error}</span>
        </div>
      )}

      {loading && !overview ? (
        <div className="rounded-xl border border-border bg-card p-8 text-center text-sm text-muted-foreground">
          Loading verified career analytics…
        </div>
      ) : null}

      {overview && overview.total_tracked_applications === 0 && (
        <div className="rounded-xl border border-border bg-card p-6">
          <div className="flex items-start gap-3">
            <BarChart3 className="mt-0.5 h-5 w-5 text-primary" />
            <div className="space-y-1.5">
              <h2 className="text-base font-semibold">No tracked applications in this window yet</h2>
              <p className="text-sm text-muted-foreground">
                We never fabricate placeholder charts. Submit or log applications in the Tracker or apply to matched jobs to populate real funnel and response metrics.
              </p>
              <div className="pt-2 flex gap-2">
                <Button size="sm" asChild>
                  <Link href="/jobs">Browse matched jobs</Link>
                </Button>
                <Button variant="outline" size="sm" asChild>
                  <Link href="/tracker">Open Application Tracker</Link>
                </Button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* OVERVIEW TAB */}
      {overview && tab === "overview" && (
        <section className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard
              label="Tracked Applications"
              value={String(overview.total_tracked_applications)}
              detail={`${overview.verified_hirist_submissions} verified Hirist · ${overview.external_applications} external`}
            />
            <KpiCard
              label="Substantive Response Rate"
              value={formatRate(overview.response_rate)}
              detail={overview.response_rate.note}
            />
            <KpiCard
              label="Interview Conversion"
              value={formatRate(overview.interview_rate)}
              detail={`${overview.with_interviews} applications reached interview`}
            />
            <KpiCard
              label="Offer Conversion"
              value={formatRate(overview.offer_rate)}
              detail={`${overview.offers} offers (${overview.accepted_offers} accepted)`}
            />
          </div>

          {overview.mailbox_sync_coverage_note && (
            <p className="rounded-lg border border-border bg-card px-4 py-2.5 text-xs text-muted-foreground">
              {overview.mailbox_sync_coverage_note}
            </p>
          )}

          <div className="grid gap-6 lg:grid-cols-2">
            <EChartBox
              title="Application & Interview Activity"
              caption={`Daily distinct activity (${activity?.window_label ?? windowVal})`}
              option={activityChartOption}
              tableColumns={["Date", "Applications", "Responses", "Interviews"]}
              tableRows={(activity?.buckets ?? []).map((b) => ({
                Date: b.date,
                Applications: b.applications,
                Responses: b.responses,
                Interviews: b.interviews,
              }))}
            />
            <EChartBox
              title="Hiring Conversion Funnel"
              caption={funnel?.note || "Distinct-application cohort progression"}
              option={funnelChartOption}
              tableColumns={["Stage", "Count", "Conversion %"]}
              tableRows={(funnel?.stages ?? []).map((s) => ({
                Stage: s.label,
                Count: s.count,
                "Conversion %":
                  s.conversion_from_applied_pct !== null
                    ? `${s.conversion_from_applied_pct.toFixed(1)}%`
                    : "—",
              }))}
            />
          </div>
        </section>
      )}

      {/* APPLICATIONS TAB */}
      {overview && tab === "applications" && (
        <section className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-3">
            <KpiCard
              label="Substantive Employer Replies"
              value={String(responses?.substantive_responses ?? 0)}
              detail={`${responses?.automated_acknowledgements ?? 0} automated acknowledgements separated`}
            />
            <KpiCard
              label="Median First Response"
              value={
                responses?.median_hours_to_first_response != null
                  ? `${responses.median_hours_to_first_response.toFixed(1)}h`
                  : "—"
              }
              detail={
                responses?.avg_hours_to_first_response != null
                  ? `Mean ${responses.avg_hours_to_first_response.toFixed(1)}h`
                  : "Insufficient timed replies"
              }
            />
            <KpiCard
              label="Uncertain Submissions Excluded"
              value={String(overview.uncertain_submissions_excluded)}
              detail="Drafts, cancelled, and uncertain runs are excluded from verified counts"
            />
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <EChartBox
              title="Time to First Substantive Response"
              caption={responses?.sync_limitation_note || "Hours from application to first non-automated reply"}
              option={responseTimingOption}
              tableColumns={["Bucket", "Count"]}
              tableRows={Object.entries(responses?.distribution_buckets ?? {}).map(
                ([Bucket, Count]) => ({ Bucket, Count }),
              )}
            />
            <EChartBox
              title="Stage Progression"
              caption={funnel?.note || "Distinct application cohort counts"}
              option={funnelChartOption}
              tableColumns={["Stage", "Count"]}
              tableRows={(funnel?.stages ?? []).map((s) => ({
                Stage: s.label,
                Count: s.count,
              }))}
            />
          </div>
        </section>
      )}

      {/* SOURCES & ROLES TAB */}
      {tab === "sources" && (
        <section className="space-y-6">
          <EChartBox
            title="Source Performance"
            caption={`Minimum ${sources?.min_sample_size ?? 3} applications before treating rates as reliable`}
            option={sourceChartOption}
            tableColumns={["Source", "Apps", "Responses", "Interviews", "Response %"]}
            tableRows={(sources?.items ?? []).map((s) => ({
              Source: s.dimension_value,
              Apps: s.applications,
              Responses: s.responses,
              Interviews: s.interviews,
              "Response %":
                s.response_rate_pct !== null
                  ? `${s.response_rate_pct.toFixed(1)}%${s.insufficient_sample ? " *" : ""}`
                  : "—",
            }))}
          />

          <div className="grid gap-6 lg:grid-cols-2">
            <DimensionTable title="Performance by Target Role" data={roles} />
            <DimensionTable title="Performance by Employer" data={employers} />
          </div>
        </section>
      )}

      {/* RESUMES TAB */}
      {tab === "resumes" && (
        <section className="space-y-6">
          <EChartBox
            title="Resume Version Attribution"
            caption="Outcomes attributed to the actual resume version recorded on each application"
            option={resumeChartOption}
            tableColumns={["Resume Version", "Apps", "Responses", "Interviews", "ATS %"]}
            tableRows={(resumes?.items ?? []).map((r) => ({
              "Resume Version": `${r.resume_title} v${r.version_number}`,
              Apps: r.applications_count,
              Responses: r.responses_count,
              Interviews: r.interviews_count,
              "ATS %": r.ats_alignment_score != null ? `${r.ats_alignment_score.toFixed(0)}%` : "—",
            }))}
          />
        </section>
      )}

      {/* SKILLS & CAREER INSIGHTS TAB */}
      {tab === "skills" && (
        <section className="space-y-6">
          <div className="grid gap-6 lg:grid-cols-2">
            <EChartBox
              title="Top Requested Skills (Deduplicated Jobs)"
              caption={skills?.limitation_note || "Deduplicated by canonical job fingerprint"}
              option={skillDemandOption}
              height={320}
              tableColumns={["Skill", "Job Demand", "In Candidate Evidence"]}
              tableRows={(skills?.top_requested_skills ?? []).map((s) => ({
                Skill: s.skill,
                "Job Demand": s.demand_count,
                "In Candidate Evidence": s.supported_by_candidate ? "Yes" : "Gap",
              }))}
            />

            <div className="rounded-xl border border-border bg-card p-5 space-y-4">
              <div className="flex items-center justify-between gap-2">
                <div>
                  <h3 className="flex items-center gap-1.5 text-base font-semibold">
                    <Sparkles className="h-4 w-4 text-primary" />
                    Grounded Career Insights
                  </h3>
                  <p className="text-xs text-muted-foreground">
                    {insights?.ai_generated
                      ? `AI synthesis (${insights.model_used})`
                      : `Deterministic evidence summary (${insights?.provider_status ?? "ready"})`}
                  </p>
                </div>
                <Button
                  variant="outline"
                  size="sm"
                  disabled={refreshingInsights}
                  onClick={() => void handleRefreshInsights()}
                >
                  <RefreshCw className={`mr-1.5 h-3.5 w-3.5 ${refreshingInsights ? "animate-spin" : ""}`} />
                  Refresh
                </Button>
              </div>

              <div className="space-y-3">
                {(insights?.insights ?? []).map((card, idx) => (
                  <div key={idx} className="rounded-lg border border-border bg-background p-3.5 space-y-1.5">
                    <div className="flex items-center justify-between text-xs text-muted-foreground">
                      <span className="font-semibold uppercase tracking-wide text-primary">
                        {card.category}
                      </span>
                      <span>
                        n={card.sample_size} · {card.observation_period}
                      </span>
                    </div>
                    <p className="text-sm font-medium text-foreground">{card.finding}</p>
                    <p className="text-xs text-muted-foreground">{card.limitation}</p>
                    <div className="pt-1 flex items-center justify-between gap-2">
                      <span className="text-xs text-foreground">{card.suggested_action}</span>
                      <Link
                        href={card.action_url || "/tracker"}
                        className="shrink-0 text-xs font-semibold text-primary underline underline-offset-4"
                      >
                        Open
                      </Link>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </section>
      )}
    </main>
  );
}

function KpiCard({
  label,
  value,
  detail,
}: {
  label: string;
  value: string;
  detail: string;
}) {
  return (
    <div className="rounded-xl border border-border bg-card p-5">
      <p className="text-xs font-medium text-muted-foreground">{label}</p>
      <p className="mt-2 text-2xl font-semibold text-foreground">{value}</p>
      <p className="mt-1 text-xs text-muted-foreground">{detail}</p>
    </div>
  );
}

function DimensionTable({
  title,
  data,
}: {
  title: string;
  data: DimensionPerformanceResponse | null;
}) {
  const items = data?.items ?? [];
  return (
    <div className="rounded-xl border border-border bg-card p-5">
      <h3 className="text-base font-semibold">{title}</h3>
      <p className="mb-3 text-xs text-muted-foreground">
        Rates with fewer than {data?.min_sample_size ?? 3} applications are marked as small sample.
      </p>
      {items.length === 0 ? (
        <p className="text-sm text-muted-foreground">No records for this window.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-border text-muted-foreground">
                <th className="py-2 pr-3 font-medium">Name</th>
                <th className="py-2 pr-3 font-medium">Apps</th>
                <th className="py-2 pr-3 font-medium">Responses</th>
                <th className="py-2 pr-3 font-medium">Interviews</th>
                <th className="py-2 font-medium">Response %</th>
              </tr>
            </thead>
            <tbody>
              {items.map((item) => (
                <tr key={item.dimension_value} className="border-b border-border/50 last:border-0">
                  <td className="py-2 pr-3 font-medium text-foreground">{item.dimension_value}</td>
                  <td className="py-2 pr-3">{item.applications}</td>
                  <td className="py-2 pr-3">{item.responses}</td>
                  <td className="py-2 pr-3">{item.interviews}</td>
                  <td className="py-2">
                    {item.response_rate_pct != null
                      ? `${item.response_rate_pct.toFixed(1)}%${item.insufficient_sample ? " *" : ""}`
                      : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
