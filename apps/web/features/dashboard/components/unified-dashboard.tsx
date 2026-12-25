"use client";

import { useAuth } from "@clerk/nextjs";
import {
  AlertTriangle,
  ArrowRight,
  Bell,
  Briefcase,
  Calendar,
  CheckCircle2,
  Clock,
  Sparkles,
} from "lucide-react";
import {routes,trackerLink} from "@/config/workspaces";
import Link from "next/link";
import { useEffect, useState } from "react";

import {
  unifiedDashboardOverviewUrl,
  type UnifiedDashboardOverview,
} from "@/features/analytics/api/client";

export function UnifiedDashboard() {
  const { getToken } = useAuth();
  const [data, setData] = useState<UnifiedDashboardOverview | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const token = await getToken();
        if (!token) return;
        const res = await fetch(unifiedDashboardOverviewUrl(), {
          headers: { Authorization: `Bearer ${token}` },
          cache: "no-store",
        });
        if (!res.ok) throw new Error(`Dashboard overview failed (${res.status})`);
        if (active) setData(await res.json());
      } catch (err) {
        if (active) setError(err instanceof Error ? err.message : "Could not load summary");
      }
    })();
    return () => {
      active = false;
    };
  }, [getToken]);

  if (error) {
    return (
      <div className="mb-8 rounded-xl border border-border bg-card p-4 text-xs text-muted-foreground">
        Workspace summary temporarily unavailable ({error}).
      </div>
    );
  }

  if (!data) {
    return (
      <div className="mb-8 rounded-xl border border-border bg-card p-5 text-sm text-muted-foreground">
        Loading dashboard…
      </div>
    );
  }

  const summary = data.career_summary ?? {};

  return (
    <section aria-label="Career command center" className="mb-10 space-y-5">
      {data.sync_warnings.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-500/40 bg-amber-50/70 px-4 py-3 text-xs text-amber-950">
          <div className="flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            <span>{data.sync_warnings[0]}</span>
          </div>
          <Link href={routes.integrations} className="font-semibold underline underline-offset-4">
            Check Integrations
          </Link>
        </div>
      )}

      {/* Action Strip */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <ActionCard
          href={routes.applications}
          icon={<CheckCircle2 className="h-4 w-4 text-primary" />}
          label="Pending Approvals"
          value={String(data.approvals_pending_count)}
          hint="Application packets waiting"
        />
        <ActionCard
          href={routes.notifications}
          icon={<Bell className="h-4 w-4 text-primary" />}
          label="Unread Alerts"
          value={String(data.unread_notifications_count)}
          hint={`${data.recent_job_alerts_count} job alert matches`}
        />
        <ActionCard
          href={routes.followups}
          icon={<Clock className="h-4 w-4 text-primary" />}
          label="Due Follow-ups"
          value={String(data.due_followups_count)}
          hint={`${data.pending_assessments.length} assessments pending`}
        />
        <ActionCard
          href={routes.analytics}
          icon={<Sparkles className="h-4 w-4 text-primary" />}
          label="Applied · 30 days"
          value={String(summary.total_30d ?? "—")}
          hint={
            summary.response_rate_pct != null
              ? `${summary.response_rate_pct.toFixed(1)}% response rate`
              : "View funnel & insights"
          }
        />
      </div>

      <Link href={routes.matches} className="flex flex-nowrap items-center justify-between gap-3 rounded-2xl border border-border bg-accent-soft p-5 hover:bg-accent"><span><span className="block font-semibold">Recommended jobs</span><span className="text-sm">{data.recommendations_count} matches · Review fit, skills and eligibility</span></span><ArrowRight size={19}/></Link>
      {/* Upcoming Interviews & Recent Applications */}
      <div className="grid gap-4 md:grid-cols-2">
        <div className="rounded-xl border border-border bg-card p-5 space-y-3">
          <div className="flex flex-nowrap items-center justify-between gap-1">
            <h2 className="flex items-center gap-2 text-sm font-semibold">
              <Calendar className="h-4 w-4 text-primary" />
              Upcoming Interviews & Assessments
            </h2>
            <Link href={routes.interviews} className="text-xs font-medium text-primary hover:underline">
              View all
            </Link>
          </div>
          {data.upcoming_interviews.length === 0 && data.pending_assessments.length === 0 ? (
            <p className="text-xs text-muted-foreground">
              No upcoming interviews or assessments scheduled.
            </p>
          ) : (
            <ul className="space-y-2 text-xs">
              {data.upcoming_interviews.slice(0, 3).map((iv) => (
                <li key={iv.id} className="flex items-center justify-between rounded-lg border border-border/60 px-3 py-2">
                  <span className="font-medium text-foreground">{iv.title}</span>
                  <span className="text-muted-foreground">{new Date(iv.starts_at).toLocaleString()}</span>
                </li>
              ))}
              {data.pending_assessments.slice(0, 2).map((asmt) => (
                <li key={asmt.id} className="flex items-center justify-between rounded-lg border border-border/60 px-3 py-2">
                  <span className="font-medium text-foreground">{asmt.title}</span>
                  <span className="text-muted-foreground">{asmt.deadline_at?new Date(asmt.deadline_at).toLocaleString():"Assessment"}</span>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="rounded-xl border border-border bg-card p-5 space-y-3">
          <div className="flex flex-nowrap items-center justify-between gap-1">
            <h2 className="flex items-center gap-2 text-sm font-semibold">
              <Briefcase className="h-4 w-4 text-primary" />
              Recent Applications
            </h2>
            <Link href={routes.tracker} className="text-xs font-medium text-primary hover:underline">
              Open Tracker
            </Link>
          </div>
          {data.recent_applications.length === 0 ? (
            <p className="text-xs text-muted-foreground">
              No tracked applications yet. <Link className="underline" href={routes.matches}>Review matched jobs</Link>
            </p>
          ) : (
            <ul className="space-y-2 text-xs">
              {data.recent_applications.slice(0, 4).map((app) => (
                <li key={app.id} className="flex items-center justify-between rounded-lg border border-border/60 px-3 py-2">
                  <Link href={trackerLink(app.id)} className="pr-2 hover:underline">
                    <span className="font-medium text-foreground">{app.job_title}</span>
                    <span className="text-muted-foreground"> · {app.company_name}</span></Link>
                  <span className="shrink-0 rounded bg-muted px-2 py-0.5 text-[11px] font-medium">
                    {app.outcome_stage}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </section>
  );
}

function ActionCard({
  href,
  icon,
  label,
  value,
  hint,
}: {
  href: string;
  icon: React.ReactNode;
  label: string;
  value: string;
  hint: string;
}) {
  return (
    <Link
      href={href}
      className="group rounded-xl border border-border bg-card p-4 transition-colors hover:border-primary/40"
    >
      <div className="flex flex-nowrap items-center justify-between gap-1">
        <span className="text-xs font-medium text-muted-foreground">{label}</span>
        {icon}
      </div>
      <div className="mt-2 flex items-baseline justify-between">
        <span className="text-2xl font-semibold text-foreground">{value}</span>
        <ArrowRight className="h-3.5 w-3.5 text-muted-foreground transition-transform group-hover:translate-x-0.5" />
      </div>
      <p className="mt-1 text-xs text-muted-foreground">{hint}</p>
    </Link>
  );
}
