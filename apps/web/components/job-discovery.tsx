"use client";

import { useState, type ReactNode } from "react";
import { useAuth } from "@clerk/nextjs";
import { useRouter } from "next/navigation";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";
import { Card } from "./ui/card";
import { Input, Select } from "./ui/input";
import {
  jobDetailUrl,
  jobsSearchUrl,
  type JobDetail,
  type JobSearchResponse,
  type JobSummary,
} from "@/lib/jobs";
import { applicationsListUrl } from "@/features/applications/api/client";

const REGIONS = [
  { value: "", label: "All regions" },
  { value: "india", label: "India" },
  { value: "north_america", label: "North America" },
  { value: "europe", label: "Europe" },
  { value: "nordics", label: "Nordics" },
  { value: "middle_east", label: "Middle East" },
  { value: "apac", label: "Asia-Pacific" },
];

export function JobDiscovery({
  initial,
  jobs,
  panel,
  total,
  empty,
}: {
  initial?: JobSearchResponse;
  jobs?: JobSummary[];
  panel?: ReactNode;
  total?: number;
  empty?: ReactNode;
}) {
  const { getToken } = useAuth();
  const router = useRouter();
  const [data, setData] = useState<JobSearchResponse>(
    initial ?? { items: jobs ?? [], total: total ?? 0, page: 1, page_size: 20 },
  );
  const [query, setQuery] = useState("");
  const [region, setRegion] = useState("");
  const [remoteType, setRemoteType] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<JobDetail | null>(null);
  const [applicationBusy, setApplicationBusy] = useState(false);

  async function runSearch(page = 1) {
    setLoading(true);
    setError(null);
    try {
      const token = await getToken();
      const res = await fetch(
        jobsSearchUrl({
          q: query.trim() || undefined,
          region: region || undefined,
          remote_type: remoteType || undefined,
          page,
        }),
        { headers: { Authorization: `Bearer ${token}` }, cache: "no-store" },
      );
      if (!res.ok) throw new Error("Search failed.");
      setData(await res.json());
    } catch {
      setError("Could not load jobs right now. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  async function openDetail(jobId: string) {
    try {
      const token = await getToken();
      const res = await fetch(jobDetailUrl(jobId), {
        headers: { Authorization: `Bearer ${token}` },
        cache: "no-store",
      });
      if (!res.ok) throw new Error();
      setSelected(await res.json());
    } catch {
      setError("Could not load job details.");
    }
  }

  async function prepareApplication() {
    if (!selected) return;
    setApplicationBusy(true);
    setError(null);
    try {
      const token = await getToken();
      const res = await fetch(applicationsListUrl(), {
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ job_id: selected.id }),
      });
      if (!res.ok) throw new Error("Application draft could not be created.");
      router.push("/applications");
    } catch {
      setError("Could not start an application for this job.");
    } finally {
      setApplicationBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      {panel}
      <form
        className="grid gap-3 sm:grid-cols-4"
        onSubmit={(e) => {
          e.preventDefault();
          void runSearch(1);
        }}
      >
        <Input
          placeholder="Role, company, or keyword..."
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          className="sm:col-span-2"
        />
        <Select
          aria-label="Region"
          value={region}
          onChange={(e) => setRegion(e.target.value)}
        >
          {REGIONS.map((r) => (
            <option key={r.value} value={r.value}>
              {r.label}
            </option>
          ))}
        </Select>
        <Select
          aria-label="Work mode"
          value={remoteType}
          onChange={(e) => setRemoteType(e.target.value)}
        >
          <option value="">Any work mode</option>
          <option value="remote">Remote</option>
          <option value="hybrid">Hybrid</option>
          <option value="onsite">On-site</option>
        </Select>
        <div className="sm:col-span-4 flex items-center justify-between">
          <span className="text-sm text-muted-foreground">
            {data.total} verified {data.total === 1 ? "opening" : "openings"}
          </span>
          <Button type="submit" disabled={loading}>
            {loading ? "Searching..." : "Search jobs"}
          </Button>
        </div>
      </form>

      {error && (
        <p role="alert" className="rounded-lg border border-destructive/40 p-3 text-sm text-destructive">
          {error}
        </p>
      )}

      <div className="space-y-3">
        {data.items.length === 0 ? empty ?? (
          <p className="rounded-lg border border-border p-6 text-center text-sm text-muted-foreground">
            No matching jobs found. Adjust your filters or run discovery sources.
          </p>
        ) : (
          data.items.map((job) => (
            <Card
              key={job.id}
              className="p-4 transition hover:border-border-strong"
            >
              <div className="flex items-start justify-between gap-4">
                <div>
                  <h2 className="font-semibold">{job.title}</h2>
                  <p className="text-sm text-muted-foreground">
                    {job.company_name}
                    {job.location_raw ? ` • ${job.location_raw}` : ""}
                    {job.remote_type !== "unknown" ? ` • ${job.remote_type}` : ""}
                  </p>
                </div>
                <Button variant="outline" size="sm" onClick={() => void openDetail(job.id)}>
                  Inspect
                </Button>
              </div>
              <div className="mt-3 flex flex-wrap gap-1.5">
                <Badge variant={job.verification_status === "verified" ? "success" : "default"}>
                  {job.verification_status}
                </Badge>
                {job.ghost_risk_score > 0 && (
                  <Badge variant="warning">
                    Stale/risk signal: {Math.round(job.ghost_risk_score * 100)}%
                  </Badge>
                )}
                {job.skills.slice(0, 6).map((skill) => (
                  <Badge key={skill} variant="outline">
                    {skill}
                  </Badge>
                ))}
              </div>
            </Card>
          ))
        )}
      </div>

      {selected && (
        <section className="rounded-lg border border-border bg-card p-5 space-y-4">
          <div className="flex items-start justify-between gap-4">
            <div>
              <h3 className="text-xl font-semibold">{selected.title}</h3>
              <p className="text-sm text-muted-foreground">
                {selected.company_name} • {selected.location_raw ?? selected.region}
              </p>
            </div>
            <Button variant="ghost" size="sm" onClick={() => setSelected(null)}>
              Close
            </Button>
          </div>
          {selected.ghost_risk_signals.length > 0 && (
            <div className="rounded-md border border-amber-500/30 bg-amber-500/10 p-3 text-xs space-y-1">
              <p className="font-medium">Explainable risk signals (advisory only):</p>
              {selected.ghost_risk_signals.map((sig) => (
                <p key={sig.code}>• {sig.explanation}</p>
              ))}
            </div>
          )}
          <div className="text-sm whitespace-pre-wrap leading-relaxed max-h-80 overflow-y-auto">
            {selected.description_text}
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-border text-xs text-muted-foreground">
            <span>Sources tracked: {selected.provenance.length}</span>
            <div className="flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={() => void prepareApplication()}
                disabled={applicationBusy}
                className="rounded-md bg-primary px-3 py-2 font-medium text-primary-foreground disabled:opacity-60"
              >
                {applicationBusy ? "Starting…" : "Prepare application"}
              </button>
              <a
                href={selected.apply_url ?? selected.canonical_url}
                target="_blank"
                rel="noopener noreferrer"
                className="font-medium text-primary underline"
              >
                View original posting
              </a>
            </div>
          </div>
        </section>
      )}
    </div>
  );
}
