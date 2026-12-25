"use client";

import { ResultPages } from "@/components/workspace";
import { useRef } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { workspaceLink } from "@/config/workspaces";
import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@clerk/nextjs";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  loadPersonalization,
  mutateAndReload,
  candidateEvidenceUrl,
  evaluateMatchUrl,
  feedbackUrl,
  matchDetailUrl,
  refreshMatchingUrl,
} from "../api/client";
import { requestErrorMessage, requireOk } from "@/lib/request-error";
import type {
  CandidateContext,
  MatchDetail,
  RecommendationFeed,
} from "../types";

const BUCKETS = [
  { id: "", label: "Recommended" },
  { id: "best_match", label: "Best matches" },
  { id: "recent", label: "Recent" },
  { id: "remote", label: "Remote" },
  { id: "saved", label: "Saved" },
] as const;

export function PersonalizedFeed({ saved = false }: { saved?: boolean }) {
  const params = useSearchParams(),
    job = params.get("job");
  const bucket = saved
    ? "saved"
    : (BUCKETS.find((b) => b.id !== "saved" && b.id === params.get("bucket"))
        ?.id ?? "");
  const query = (params.get("q") ?? "").slice(0, 200);
  const page = Math.min(
    200,
    Math.max(1, Number.parseInt(params.get("page") ?? "1", 10) || 1),
  );
  const latest = useRef(0);
  const detailPanel = useRef<HTMLHeadingElement>(null);

  function update(changes: Record<string, string | undefined>) {
    window.history.pushState(
      null,
      "",
      workspaceLink(saved ? "saved" : "matches", {
        ...Object.fromEntries(params),
        ...changes,
      }),
    );
  }
  const { getToken } = useAuth();
  const [feed, setFeed] = useState<RecommendationFeed | null>(null);
  const [context, setContext] = useState<CandidateContext | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [evaluating, setEvaluating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [detail, setDetail] = useState<MatchDetail | null>(null);

  useEffect(() => {
    if (detail && detail.job_id === job) {
      detailPanel.current?.focus();
    }
  }, [detail, job]);
  const loadFeed = useCallback(async () => {
    const key = ++latest.current;
    setLoading(true);
    setError(null);
    setLoadError(null);
    try {
      const token = await getToken();
      const result = await loadPersonalization(token, {
        page,
        q: query || undefined,
        ...(saved ? { status: "saved" } : { bucket: bucket || undefined }),
      });
      if (key === latest.current) {
        setFeed(result.feed);
        setContext(result.context);
      }
    } catch (error) {
      if (key === latest.current) {
        setFeed(null);
        setLoadError(
          requestErrorMessage(
            error,
            "Could not load personalized recommendations.",
          ),
        );
      }
    } finally {
      if (key === latest.current) setLoading(false);
    }
  }, [bucket, getToken, query, page, saved]);
  useEffect(() => {
    void loadFeed();
    return () => {
      latest.current++;
    };
  }, [loadFeed]);
  async function handleRefresh() {
    setRefreshing(true);
    setError(null);
    try {
      const token = await getToken();
      await mutateAndReload(
        refreshMatchingUrl(false),
        {
          method: "POST",
          headers: { Authorization: `Bearer ${token}` },
        },
        "Could not refresh recommendations right now.",
        loadFeed,
      );
    } catch (error) {
      setError(
        requestErrorMessage(
          error,
          "Could not refresh recommendations right now.",
        ),
      );
    } finally {
      setRefreshing(false);
    }
  }

  async function handleFeedback(
    jobId: string,
    action: "save" | "dismiss" | "unsave",
  ) {
    setError(null);
    try {
      const token = await getToken();
      await mutateAndReload(
        feedbackUrl(),
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${token}`,
            "Content-Type": "application/json",
          },
          body: JSON.stringify({ job_id: jobId, action }),
        },
        "Could not save recommendation feedback.",
        loadFeed,
      );
    } catch (error) {
      setError(
        requestErrorMessage(error, "Could not save recommendation feedback."),
      );
    }
  }

  const openDetail = useCallback(
    async (jobId: string, runAi = false, signal?: AbortSignal) => {
      setError(null);
      if (runAi) setEvaluating(true);
      try {
        const token = await getToken();
        const res = await fetch(
          runAi ? evaluateMatchUrl(jobId) : matchDetailUrl(jobId),
          {
            signal,
            method: runAi ? "POST" : "GET",
            headers: { Authorization: `Bearer ${token}` },
            cache: "no-store",
          },
        );
        requireOk(
          res,
          "Match details are unavailable. Refresh matches to evaluate active jobs.",
        );
        const match = await res.json();
        if (!signal?.aborted) setDetail(match);
      } catch (error) {
        if (!signal?.aborted)
          setError(
            requestErrorMessage(
              error,
              "Couldn’t load this match. Refresh matches to evaluate active jobs.",
            ),
          );
      } finally {
        setEvaluating(false);
      }
    },
    [getToken],
  );
  useEffect(() => {
    setDetail(null);
    if (!job) {
      setError(null);
      return;
    }
    const controller = new AbortController();
    void openDetail(encodeURIComponent(job), false, controller.signal);
    return () => controller.abort();
  }, [job, openDetail]);
  async function confirmEvidence(evidenceId: string, confirmed: boolean) {
    setError(null);
    try {
      const token = await getToken();
      await mutateAndReload(
        candidateEvidenceUrl(evidenceId),
        {
          method: "PATCH",
          headers: {
            Authorization: `Bearer ${token}`,
            "Content-Type": "application/json",
          },
          body: JSON.stringify({ confirmed }),
        },
        "Could not update evidence confirmation.",
        loadFeed,
      );
    } catch (error) {
      setError(
        requestErrorMessage(error, "Could not update evidence confirmation."),
      );
    }
  }

  return (
    <section className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="heading-sub">
            {saved ? "Your shortlist" : "Match analysis"}
          </h2>
          <p className="text-xs text-muted-foreground mt-1">
            Scores estimate how closely your profile matches each role.
          </p>
        </div>
        <Button
          variant="accent"
          size="sm"
          onClick={() => void handleRefresh()}
          disabled={refreshing}
        >
          {refreshing ? "Refreshing..." : "Refresh matches"}
        </Button>
      </div>

      {!saved && context && context.evidence.length > 0 && (
        <details className="ws-panel">
          <summary className="cursor-pointer text-sm font-medium">
            Review profile evidence ({context.evidence.length})
          </summary>
          <div className="pt-3">
            <div className="flex items-center justify-between gap-2">
              <span className="text-sm font-medium">
                Select an item to confirm or unconfirm it.
              </span>
              {context.resume_parse_status && (
                <Badge
                  variant={
                    context.resume_parse_status === "parsed"
                      ? "success"
                      : "outline"
                  }
                >
                  Résumé: {context.resume_parse_status}
                </Badge>
              )}
            </div>
            <div className="mt-3 flex flex-wrap gap-1.5">
              {context.evidence.map((ev) => (
                <button
                  key={ev.id}
                  type="button"
                  onClick={() => void confirmEvidence(ev.id, !ev.confirmed)}
                  className="inline-flex items-center gap-1 rounded-full border border-border bg-surface px-2.5 py-1 text-xs hover:bg-muted"
                  aria-pressed={ev.confirmed}
                  title="Toggle confirmation"
                >
                  <span>{ev.title}</span>
                  <span
                    className={
                      ev.confirmed ? "text-success" : "text-muted-foreground"
                    }
                  >
                    {ev.confirmed ? "✓" : "?"}
                  </span>
                </button>
              ))}
            </div>
          </div>
        </details>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-1.5">
          {!saved &&
            BUCKETS.filter((b) => b.id !== "saved").map((b) => (
              <Button
                aria-pressed={bucket === b.id}
                key={b.label}
                variant={bucket === b.id ? "primary" : "outline"}
                size="sm"
                onClick={() => {
                  update({ page: undefined, bucket: b.id, job: undefined });
                }}
              >
                {b.label}
              </Button>
            ))}
        </div>
        <form
          className="flex flex-wrap gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            update({
              page: undefined,
              q: String(new FormData(e.currentTarget).get("q") ?? ""),
              job: undefined,
            });
          }}
        >
          <Input
            placeholder="Filter matches..."
            key={query}
            maxLength={200}
            name="q"
            aria-label="Filter matches"
            defaultValue={query}
            className="h-9 w-48"
          />
          <Button type="submit" variant="outline" size="sm">
            Filter
          </Button>
        </form>
      </div>

      {error && (
        <p
          role="alert"
          className="rounded-lg border border-destructive/40 bg-destructive-bg p-3 text-sm text-destructive"
        >
          {error}
        </p>
      )}

      {detail && detail.job_id === job && (
        <Card className="p-5 space-y-4 border-border-strong">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h3
                ref={detailPanel}
                tabIndex={-1}
                className="scroll-mt-28 text-lg font-semibold"
              >
                {detail.title}
              </h3>
              <p className="text-xs text-muted-foreground">
                {detail.company_name} • Mode: {detail.evaluation_mode} •
                Confidence: {Math.round(detail.evidence_confidence * 100)}%
              </p>
            </div>
            <div className="flex gap-2">
              <Button
                variant="accent"
                size="sm"
                disabled={evaluating}
                onClick={() => void openDetail(detail.job_id, true)}
              >
                {evaluating ? "Evaluating..." : "AI evaluation"}
              </Button>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => update({ job: undefined })}
              >
                Close
              </Button>
            </div>
          </div>

          <div className="flex flex-wrap gap-3 text-sm font-medium underline">
            <Link href={workspaceLink("jobs", { job: detail.job_id })}>
              View opening
            </Link>
            <Link href={workspaceLink("resumes", { job: detail.job_id })}>
              Tailor résumé
            </Link>
            <Link href={workspaceLink("applications", { job: detail.job_id })}>
              Prepare application
            </Link>
          </div>
          <p className="text-sm">
            {detail.eligibility_status} ·{" "}
            {detail.eligibility_reasons.join(" · ")}
          </p>
          {detail.ai_summary && (
            <p className="rounded-lg bg-surface-subtle p-3 text-sm">
              {detail.ai_summary}
            </p>
          )}

          <div className="grid gap-3 sm:grid-cols-3 text-xs">
            <div>
              <p className="font-semibold mb-1">Matched</p>
              {detail.matched_requirements.length ? (
                detail.matched_requirements.map((m) => <p key={m}>• {m}</p>)
              ) : (
                <p className="text-muted-foreground">None matched yet</p>
              )}
            </div>
            <div>
              <p className="font-semibold mb-1">Potential gaps</p>
              {detail.skill_gaps.length ? (
                detail.skill_gaps.map((g) => <p key={g}>• {g}</p>)
              ) : (
                <p className="text-muted-foreground">
                  No skill gaps identified
                </p>
              )}
            </div>
            <div>
              <p className="font-semibold mb-1">Unknown / unverified</p>
              {detail.unknown_requirements.length ? (
                detail.unknown_requirements.map((u) => <p key={u}>• {u}</p>)
              ) : (
                <p className="text-muted-foreground">
                  All checked dimensions present
                </p>
              )}
            </div>
          </div>
        </Card>
      )}
      {loadError ? (
        <div role="alert" className="ws-panel">
          {loadError}{" "}
          <Button size="sm" variant="outline" onClick={() => void loadFeed()}>
            Retry recommendations
          </Button>
        </div>
      ) : loading ? (
        <div className="space-y-3">
          {[1, 2].map((n) => (
            <Card key={n} className="h-24 animate-pulse bg-muted/60" />
          ))}
        </div>
      ) : !feed && error ? null : !feed || feed.items.length === 0 ? (
        <Card className="p-6 text-center text-sm text-muted-foreground">
          {saved
            ? "No saved jobs match this view. Save a recommendation to find it here."
            : "No recommendations match this view. Refresh matches or change your filters."}
        </Card>
      ) : (
        <div className="space-y-3">
          {feed.items.map((item) => (
            <Card key={item.job_id} className="p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h3 className="font-semibold">{item.title}</h3>
                  <p className="text-xs text-muted-foreground">
                    {item.company_name}
                    {item.location_raw ? ` • ${item.location_raw}` : ""}
                    {item.remote_type !== "unknown"
                      ? ` • ${item.remote_type}`
                      : ""}
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="accent">
                    {Math.round(item.rank_score * 100)}% fit
                  </Badge>
                  <Badge
                    variant={
                      item.eligibility_status === "eligible"
                        ? "success"
                        : item.eligibility_status === "uncertain"
                          ? "warning"
                          : "destructive"
                    }
                  >
                    {item.eligibility_status}
                  </Badge>
                </div>
              </div>

              {item.reasons.length > 0 && (
                <p className="mt-2 text-xs text-foreground">
                  {item.reasons.join(" · ")}
                </p>
              )}

              <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap gap-1">
                  {item.skill_gaps.slice(0, 3).map((gap) => (
                    <Badge key={gap} variant="outline">
                      Gap: {gap}
                    </Badge>
                  ))}
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() =>
                      void handleFeedback(
                        item.job_id,
                        item.status === "saved" ? "unsave" : "save",
                      )
                    }
                  >
                    {item.status === "saved" ? "Unsave" : "Save"}
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => void handleFeedback(item.job_id, "dismiss")}
                  >
                    Dismiss
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => update({ job: item.job_id })}
                  >
                    Inspect match
                  </Button>
                  <Button asChild size="sm">
                    <Link
                      href={workspaceLink("applications", { job: item.job_id })}
                    >
                      Prepare
                    </Link>
                  </Button>
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}

      {!loading && feed && (
        <ResultPages
          page={page}
          total={Math.min(200 * feed.page_size, feed.total)}
          pageSize={feed.page_size}
          href={(n) =>
            workspaceLink(saved ? "saved" : "matches", {
              ...Object.fromEntries(params),
              page: String(n),
              job: undefined,
            })
          }
        />
      )}
    </section>
  );
}
