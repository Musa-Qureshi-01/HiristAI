"use client";

import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@clerk/nextjs";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  candidateEvidenceUrl,
  evaluateMatchUrl,
  feedbackUrl,
  matchDetailUrl,
  loadPersonalization,
  mutateAndReload,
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

export function PersonalizedFeed() {
  const { getToken } = useAuth();
  const [feed, setFeed] = useState<RecommendationFeed | null>(null);
  const [context, setContext] = useState<CandidateContext | null>(null);
  const [bucket, setBucket] = useState<string>("");
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [evaluating, setEvaluating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [detail, setDetail] = useState<MatchDetail | null>(null);

  const loadFeed = useCallback(
    async (selectedBucket = bucket, search = query) => {
      setLoading(true);
      setError(null);
      setLoadError(null);
      try {
        const token = await getToken();
        const params =
          selectedBucket === "saved"
            ? { status: "saved", q: search || undefined }
            : { bucket: selectedBucket || undefined, q: search || undefined };
        const result = await loadPersonalization(token, params);
        setFeed(result.feed);
        setContext(result.context);
      } catch (error) {
        setLoadError(requestErrorMessage(error, "Could not load personalized recommendations."));
      } finally {
        setLoading(false);
      }
    },
    [bucket, getToken, query],
  );

  useEffect(() => {
    void loadFeed();
  }, [loadFeed]);

  async function handleRefresh() {
    setRefreshing(true);
    setError(null);
    try {
      const token = await getToken();
      await mutateAndReload(refreshMatchingUrl(false), {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      }, "Could not refresh recommendations right now.", loadFeed);
    } catch (error) {
      setError(requestErrorMessage(error, "Could not refresh recommendations right now."));
    } finally {
      setRefreshing(false);
    }
  }

  async function handleFeedback(jobId: string, action: "save" | "dismiss" | "unsave") {
    setError(null);
    try {
      const token = await getToken();
      await mutateAndReload(feedbackUrl(), {
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ job_id: jobId, action }),
      }, "Could not save recommendation feedback.", loadFeed);
    } catch (error) {
      setError(requestErrorMessage(error, "Could not save recommendation feedback."));
    }
  }

  async function openDetail(jobId: string, runAi = false) {
    setError(null);
    if (runAi) setEvaluating(true);
    try {
      const token = await getToken();
      const res = await fetch(runAi ? evaluateMatchUrl(jobId) : matchDetailUrl(jobId), {
        method: runAi ? "POST" : "GET",
        headers: { Authorization: `Bearer ${token}` },
        cache: "no-store",
      });
      requireOk(res, "Could not load match analysis.");
      setDetail(await res.json());
    } catch (error) {
      setError(requestErrorMessage(error, "Could not load match analysis."));
    } finally {
      setEvaluating(false);
    }
  }

  async function confirmEvidence(evidenceId: string, confirmed: boolean) {
    setError(null);
    try {
      const token = await getToken();
      await mutateAndReload(candidateEvidenceUrl(evidenceId), {
        method: "PATCH",
        headers: {
          Authorization: `Bearer ${token}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ confirmed }),
      }, "Could not update evidence confirmation.", loadFeed);
    } catch (error) {
      setError(requestErrorMessage(error, "Could not update evidence confirmation."));
    }
  }

  return (
    <section className="mt-10 space-y-6 border-t border-border pt-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="heading-sub">Personalized matches</h2>
          <p className="text-xs text-muted-foreground mt-1">
            Profile alignment estimate — not an employer ATS score or interview guarantee.
          </p>
        </div>
        <Button variant="accent" size="sm" onClick={() => void handleRefresh()} disabled={refreshing}>
          {refreshing ? "Refreshing..." : "Refresh matches"}
        </Button>
      </div>

      {!loadError && context && context.evidence.length > 0 && (
        <Card className="p-4">
          <div className="flex items-center justify-between gap-2">
            <span className="text-sm font-medium">
              Candidate context v{context.context_version} ({context.evidence.length} evidence items)
            </span>
            {context.resume_parse_status && (
              <Badge variant={context.resume_parse_status === "parsed" ? "success" : "outline"}>
                Résumé: {context.resume_parse_status}
              </Badge>
            )}
          </div>
          <div className="mt-3 flex flex-wrap gap-1.5">
            {context.evidence.slice(0, 12).map((ev) => (
              <button
                key={ev.id}
                type="button"
                onClick={() => void confirmEvidence(ev.id, !ev.confirmed)}
                className="inline-flex items-center gap-1 rounded-full border border-border bg-surface px-2.5 py-1 text-xs hover:bg-muted"
                title="Click to toggle confirmation"
              >
                <span>{ev.title}</span>
                <span className={ev.confirmed ? "text-success" : "text-muted-foreground"}>
                  {ev.confirmed ? "✓" : "?"}
                </span>
              </button>
            ))}
          </div>
        </Card>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-1.5">
          {BUCKETS.map((b) => (
            <Button
              key={b.label}
              variant={bucket === b.id ? "primary" : "outline"}
              size="sm"
              onClick={() => {
                setBucket(b.id);
                void loadFeed(b.id, query);
              }}
            >
              {b.label}
            </Button>
          ))}
        </div>
        <form
          className="flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            void loadFeed(bucket, query);
          }}
        >
          <Input
            placeholder="Filter matches..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="h-9 w-48"
          />
          <Button type="submit" variant="outline" size="sm">
            Filter
          </Button>
        </form>
      </div>

      {error && (
        <p role="alert" className="rounded-lg border border-destructive/40 bg-destructive-bg p-3 text-sm text-destructive">
          {error}
        </p>
      )}

      {loadError ? (
        <div role="alert" className="rounded-lg border border-destructive/40 bg-destructive-bg p-3 text-sm text-destructive">
          <p>{loadError}</p>
          <Button type="button" variant="outline" size="sm" className="mt-2" disabled={loading}
            onClick={() => void loadFeed()}>
            Retry recommendations
          </Button>
        </div>
      ) : loading ? (
        <div className="space-y-3">
          {[1, 2].map((n) => (
            <Card key={n} className="h-24 animate-pulse bg-muted/60" />
          ))}
        </div>
      ) : feed?.items.length === 0 ? (
        <Card className="p-6 text-center text-sm text-muted-foreground">
          No personalized recommendations yet. Click <strong>Refresh matches</strong> to evaluate active jobs against your profile.
        </Card>
      ) : feed ? (
        <div className="space-y-3">
          {feed.items.map((item) => (
            <Card key={item.job_id} className="p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h3 className="font-semibold">{item.title}</h3>
                  <p className="text-xs text-muted-foreground">
                    {item.company_name}
                    {item.location_raw ? ` • ${item.location_raw}` : ""}
                    {item.remote_type !== "unknown" ? ` • ${item.remote_type}` : ""}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <Badge variant="accent">{Math.round(item.rank_score * 100)}% fit</Badge>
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
                <p className="mt-2 text-xs text-foreground">{item.reasons.join(" · ")}</p>
              )}

              <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap gap-1">
                  {item.skill_gaps.slice(0, 3).map((gap) => (
                    <Badge key={gap} variant="outline">
                      Gap: {gap}
                    </Badge>
                  ))}
                </div>
                <div className="flex items-center gap-2">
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
                    {item.status === "saved" ? "Saved" : "Save"}
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => void handleFeedback(item.job_id, "dismiss")}
                  >
                    Dismiss
                  </Button>
                  <Button variant="outline" size="sm" onClick={() => void openDetail(item.job_id)}>
                    Inspect match
                  </Button>
                </div>
              </div>
            </Card>
          ))}
        </div>
      ) : null}

      {detail && (
        <Card className="p-5 space-y-4 border-border-strong">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h3 className="text-lg font-semibold">{detail.title}</h3>
              <p className="text-xs text-muted-foreground">
                {detail.company_name} • Mode: {detail.evaluation_mode} • Confidence:{" "}
                {Math.round(detail.evidence_confidence * 100)}%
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
              <Button variant="ghost" size="sm" onClick={() => setDetail(null)}>
                Close
              </Button>
            </div>
          </div>

          {detail.ai_summary && (
            <p className="rounded-lg bg-surface-subtle p-3 text-sm">{detail.ai_summary}</p>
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
                <p className="text-muted-foreground">No skill gaps identified</p>
              )}
            </div>
            <div>
              <p className="font-semibold mb-1">Unknown / unverified</p>
              {detail.unknown_requirements.length ? (
                detail.unknown_requirements.map((u) => <p key={u}>• {u}</p>)
              ) : (
                <p className="text-muted-foreground">All checked dimensions present</p>
              )}
            </div>
          </div>
        </Card>
      )}
    </section>
  );
}
