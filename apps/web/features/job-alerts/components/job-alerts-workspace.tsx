"use client";

import { useAuth } from "@clerk/nextjs";
import { Pause, Play, Plus, Sparkles, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  jobAlertDetailUrl,
  jobAlertMatchesUrl,
  jobAlertPauseUrl,
  jobAlertPreviewUrl,
  jobAlertResumeUrl,
  jobAlertsListUrl,
} from "../api/client";

type AlertRule = {
  id: string;
  name: string;
  mode: string;
  frequency: string;
  min_match_score: number;
  include_unknown_compensation: boolean;
  max_posting_age_days: number | null;
  is_active: boolean;
  match_count: number;
  last_evaluated_at: string | null;
  last_notified_at: string | null;
};

type MatchPreviewItem = {
  job_id: string;
  title: string;
  company_name: string;
  location_raw: string | null;
  remote_type: string;
  match_score: number | null;
  reasons: string[];
  compensation_unknown: boolean;
  posting_age_unknown: boolean;
};

function splitCsv(val: string): string[] {
  return val
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
}

export function JobAlertsWorkspace() {
  const { getToken } = useAuth();
  const [alerts, setAlerts] = useState<AlertRule[]>([]);
  const [previewItems, setPreviewItems] = useState<MatchPreviewItem[]>([]);
  const [historyItems, setHistoryItems] = useState<MatchPreviewItem[]>([]);
  const [selectedAlertId, setSelectedAlertId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [name, setName] = useState("");
  const [mode, setMode] = useState("intelligent");
  const [frequency, setFrequency] = useState("immediate");
  const [targetTitles, setTargetTitles] = useState("");
  const [keywords, setKeywords] = useState("");
  const [skills, setSkills] = useState("");
  const [remoteType, setRemoteType] = useState("");
  const [salaryMin, setSalaryMin] = useState("");
  const [includeUnknownComp, setIncludeUnknownComp] = useState(true);
  const [minMatchScore, setMinMatchScore] = useState(0);
  const [maxAgeDays, setMaxAgeDays] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const authFetch = useCallback(
    async (url: string, init?: RequestInit) => {
      const token = await getToken();
      return fetch(url, {
        ...init,
        headers: {
          "Content-Type": "application/json",
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
          ...(init?.headers ?? {}),
        },
      });
    },
    [getToken],
  );

  const loadAlerts = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await authFetch(jobAlertsListUrl());
      if (!res.ok) throw new Error(`Failed to load job alerts (${res.status})`);
      setAlerts(await res.json());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load job alerts.");
    } finally {
      setLoading(false);
    }
  }, [authFetch]);

  useEffect(() => {
    void loadAlerts();
  }, [loadAlerts]);

  function buildPayload() {
    return {
      name: name.trim() || "Target Role Alert",
      mode,
      frequency,
      min_match_score: Number(minMatchScore) || 0,
      include_unknown_compensation: includeUnknownComp,
      max_posting_age_days: maxAgeDays ? Number(maxAgeDays) : null,
      filters: {
        target_titles: splitCsv(targetTitles),
        included_keywords: splitCsv(keywords),
        required_skills: splitCsv(skills),
        remote_types: remoteType ? [remoteType] : [],
        salary_min: salaryMin ? Number(salaryMin) : null,
      },
    };
  }

  async function handlePreview() {
    setError(null);
    const payload = buildPayload();
    const res = await authFetch(jobAlertPreviewUrl(), {
      method: "POST",
      body: JSON.stringify({
        mode: payload.mode,
        filters: payload.filters,
        min_match_score: payload.min_match_score,
        include_unknown_compensation: payload.include_unknown_compensation,
        max_posting_age_days: payload.max_posting_age_days,
      }),
    });
    if (res.ok) {
      const data = await res.json();
      setPreviewItems(data.items ?? []);
      setSelectedAlertId(null);
    }
  }

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim()) return;
    setSubmitting(true);
    setError(null);
    try {
      const res = await authFetch(jobAlertsListUrl(), {
        method: "POST",
        body: JSON.stringify(buildPayload()),
      });
      if (!res.ok) throw new Error(`Create failed (${res.status})`);
      setName("");
      await loadAlerts();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to create alert.");
    } finally {
      setSubmitting(false);
    }
  }

  async function togglePause(rule: AlertRule) {
    const url = rule.is_active ? jobAlertPauseUrl(rule.id) : jobAlertResumeUrl(rule.id);
    const res = await authFetch(url, { method: "POST" });
    if (res.ok) await loadAlerts();
  }

  async function handleDelete(id: string) {
    const res = await authFetch(jobAlertDetailUrl(id), { method: "DELETE" });
    if (res.ok) await loadAlerts();
  }

  async function loadMatches(id: string) {
    setSelectedAlertId(id);
    const res = await authFetch(jobAlertMatchesUrl(id));
    if (res.ok) setHistoryItems(await res.json());
  }

  return (
    <div className="space-y-6">
      <div className="border-b border-border pb-5">
        <p className="text-xs font-semibold uppercase tracking-[0.18em] text-primary">Job Alerts</p>
        <h1 className="mt-1 font-display text-3xl text-foreground">
          Configurable Job Alerts &amp; Smart Matching
        </h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Combine structured role filters with your candidate profile suitability score and preview matching roles before activating.
        </p>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-300 bg-rose-50 px-4 py-3 text-sm text-rose-900">
          {error}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <form onSubmit={handleCreate} className="space-y-4 rounded-2xl border border-border bg-card p-5">
            <h2 className="text-base font-semibold text-foreground">Create Job Alert</h2>
            <div className="grid gap-3 sm:grid-cols-3">
              <div className="sm:col-span-2">
                <label className="block text-xs font-medium text-muted-foreground">Alert name</label>
                <input
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Senior Backend Remote"
                  className="mt-1 w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-muted-foreground">Mode</label>
                <select
                  value={mode}
                  onChange={(e) => setMode(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
                >
                  <option value="intelligent">Intelligent matching</option>
                  <option value="search">Search filters only</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-muted-foreground">Target titles (comma-separated)</label>
                <input
                  value={targetTitles}
                  onChange={(e) => setTargetTitles(e.target.value)}
                  placeholder="Backend Engineer, Platform"
                  className="mt-1 w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-muted-foreground">Required skills</label>
                <input
                  value={skills}
                  onChange={(e) => setSkills(e.target.value)}
                  placeholder="Python, PostgreSQL"
                  className="mt-1 w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-muted-foreground">Work mode</label>
                <select
                  value={remoteType}
                  onChange={(e) => setRemoteType(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
                >
                  <option value="">Any</option>
                  <option value="remote">Remote</option>
                  <option value="hybrid">Hybrid</option>
                  <option value="onsite">Onsite</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-muted-foreground">Keywords</label>
                <input
                  value={keywords}
                  onChange={(e) => setKeywords(e.target.value)}
                  placeholder="distributed, API"
                  className="mt-1 w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-muted-foreground">Min salary (annual)</label>
                <input
                  type="number"
                  value={salaryMin}
                  onChange={(e) => setSalaryMin(e.target.value)}
                  placeholder="140000"
                  className="mt-1 w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-muted-foreground">Frequency</label>
                <select
                  value={frequency}
                  onChange={(e) => setFrequency(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
                >
                  <option value="immediate">Immediate</option>
                  <option value="daily">Daily</option>
                  <option value="weekly">Weekly</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-muted-foreground">Min match score (%)</label>
                <input
                  type="number"
                  min={0}
                  max={100}
                  value={minMatchScore}
                  onChange={(e) => setMinMatchScore(Number(e.target.value) || 0)}
                  className="mt-1 w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-muted-foreground">Max age (days)</label>
                <input
                  type="number"
                  min={1}
                  max={180}
                  value={maxAgeDays}
                  onChange={(e) => setMaxAgeDays(e.target.value)}
                  placeholder="14"
                  className="mt-1 w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
                />
              </div>
              <label className="flex items-center gap-2 pt-5 text-xs text-foreground">
                <input
                  type="checkbox"
                  checked={includeUnknownComp}
                  onChange={(e) => setIncludeUnknownComp(e.target.checked)}
                />
                Include unlisted salary
              </label>
            </div>
            <div className="flex flex-wrap justify-end gap-2">
              <Button type="button" variant="outline" size="sm" onClick={() => void handlePreview()}>
                <Sparkles className="mr-1.5 h-3.5 w-3.5" /> Preview Matches
              </Button>
              <Button type="submit" size="sm" disabled={submitting}>
                <Plus className="mr-1.5 h-3.5 w-3.5" /> {submitting ? "Creating..." : "Create Alert"}
              </Button>
            </div>
          </form>

          <section className="space-y-3">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-muted-foreground">
              Your Alert Library
            </h2>
            {loading ? (
              <div className="h-24 animate-pulse rounded-2xl border border-border bg-card/60" />
            ) : alerts.length === 0 ? (
              <div className="rounded-2xl border border-border bg-card p-6 text-sm text-muted-foreground">
                No alerts configured yet. Create your first alert above.
              </div>
            ) : (
              <div className="space-y-3">
                {alerts.map((a) => (
                  <div
                    key={a.id}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-border bg-card p-4"
                  >
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-medium text-foreground">{a.name}</span>
                        <span
                          className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                            a.is_active ? "bg-emerald-500/10 text-emerald-700" : "bg-secondary text-muted-foreground"
                          }`}
                        >
                          {a.is_active ? a.frequency : "paused"}
                        </span>
                      </div>
                      <p className="mt-1 text-xs text-muted-foreground">
                        Mode: {a.mode} · Matches: {a.match_count} · Last evaluated:{" "}
                        {a.last_evaluated_at ? new Date(a.last_evaluated_at).toLocaleString() : "Pending"}
                      </p>
                    </div>
                    <div className="flex items-center gap-1.5">
                      <Button size="sm" variant="outline" onClick={() => void loadMatches(a.id)}>
                        Matches
                      </Button>
                      <Button size="sm" variant="outline" onClick={() => void togglePause(a)}>
                        {a.is_active ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
                      </Button>
                      <Button size="sm" variant="ghost" onClick={() => void handleDelete(a.id)}>
                        <Trash2 className="h-3.5 w-3.5" />
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>

        <aside className="rounded-2xl border border-border bg-card p-5 space-y-3">
          <h2 className="text-sm font-semibold text-foreground">
            {selectedAlertId ? "Alert Match History" : "Live Matching Preview"}
          </h2>
          {(selectedAlertId ? historyItems : previewItems).length === 0 ? (
            <p className="text-xs text-muted-foreground">
              Click Preview Matches or select Matches on an existing alert to inspect qualifying roles.
            </p>
          ) : (
            <ul className="space-y-2.5">
              {(selectedAlertId ? historyItems : previewItems).map((m) => (
                <li key={m.job_id} className="rounded-xl border border-border bg-background/60 p-3 text-xs space-y-1">
                  <div className="font-semibold text-foreground">{m.title}</div>
                  <div className="text-muted-foreground">
                    {m.company_name} · {m.location_raw || m.remote_type}
                  </div>
                  {m.match_score !== null && (
                    <div className="font-medium text-primary">Match score: {m.match_score.toFixed(0)}%</div>
                  )}
                  <div className="text-muted-foreground">{m.reasons.join(" · ")}</div>
                </li>
              ))}
            </ul>
          )}
        </aside>
      </div>
    </div>
  );
}
