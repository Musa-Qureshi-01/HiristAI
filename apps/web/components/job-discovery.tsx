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
  loadJobs,
  type JobDetail,
  type JobSearchResponse,
  type JobSummary,
  type MetadataJob,
} from "@/lib/jobs";
import { applicationsListUrl } from "@/features/applications/api/client";
import { requestErrorMessage } from "@/lib/request-error";

type JobSource = "catalog" | "jobspy" | "remote_feeds";

const REGIONS = [
  { value: "", label: "All regions" },
  { value: "india", label: "India" },
  { value: "north_america", label: "North America" },
  { value: "europe", label: "Europe" },
  { value: "nordics", label: "Nordics" },
  { value: "middle_east", label: "Middle East" },
  { value: "apac", label: "Asia-Pacific" },
];

const BOARD_LABELS = {
  linkedin: "LinkedIn India",
  naukri: "Naukri",
  indeed: "Indeed India",
  glassdoor: "Glassdoor India",
  bayt: "Bayt India",
};

function BoardBadges({ job }: { job: JobSummary }) {
  if (job.source_remote) return <Badge variant="outline">{job.source_attribution}</Badge>;
  if (!job.source_board) return null;
  return (
    <>
      <Badge variant="outline">{BOARD_LABELS[job.source_board]}</Badge>
      <Badge variant="outline">
        {job.degree_requirement === "btech_or_equivalent_listed"
          ? "BTech or equivalent listed"
          : "Degree requirement unknown"}
      </Badge>
    </>
  );
}

function MetadataJobCard({ job }: { job: MetadataJob }) {
  return (
    <Card className="flex flex-wrap items-start justify-between gap-4 p-4">
      <div>
        <h2 className="font-semibold">{job.title}</h2>
        <p className="text-sm text-muted-foreground">
          {job.company_name}{job.location_raw && ` • ${job.location_raw}`}
        </p>
      </div>
      <a href={job.apply_url} target="_blank" rel="noopener noreferrer"
        className="text-sm font-medium text-primary underline">
        Apply
      </a>
    </Card>
  );
}

export function JobDiscovery({
  initial,
  initialError,
  jobs,
  panel,
  total,
  empty,
}: {
  initial?: JobSearchResponse;
  initialError?: string;
  jobs?: JobSearchResponse["items"];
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
  const [source, setSource] = useState<JobSource>("catalog");
  const [loading, setLoading] = useState(false);
  const [searchError, setSearchError] = useState<{ message: string; page: number; source: JobSource } | null>(
    initialError ? { message: initialError, page: 1, source: "catalog" } : null,
  );
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<JobDetail | MetadataJob | null>(null);
  const [applicationBusy, setApplicationBusy] = useState(false);

  async function runSearch(page = 1, nextSource = source) {
    setLoading(true);
    setError(null);
    try {
      const token = await getToken();
      const result = await loadJobs(token, {
        q: query.trim() || undefined,
        region: region || undefined,
        remote_type: remoteType || undefined,
        source: nextSource !== "catalog" ? nextSource : undefined,
        page,
      });
      setData(result);
      setSource(nextSource);
      setSelected(null);
      setSearchError(null);
    } catch (error) {
      setSearchError({
        message: requestErrorMessage(error, "Could not load jobs right now. Please try again."),
        page,
        source: nextSource,
      });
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
      <div role="group" aria-label="Listing source" className="flex flex-wrap gap-2">
        <Button type="button" variant={source === "catalog" ? "primary" : "outline"}
          aria-pressed={source === "catalog"}
          disabled={loading} onClick={() => void runSearch(1, "catalog")}>
          Employer career sites
        </Button>
        <Button type="button" variant={source === "jobspy" ? "primary" : "outline"}
          aria-pressed={source === "jobspy"}
          disabled={loading} onClick={() => void runSearch(1, "jobspy")}>
          Job boards
        </Button>
        <Button type="button" variant={source === "remote_feeds" ? "primary" : "outline"}
          aria-pressed={source === "remote_feeds"}
          disabled={loading} onClick={() => void runSearch(1, "remote_feeds")}>
          Remote job feeds
        </Button>
      </div>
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
            {!searchError && !loading && <>{data.total} {source === "catalog" ? "verified " : ""}{data.total === 1 ? "opening" : "openings"}</>}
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

      {searchError && (
        <div role="alert" className="rounded-lg border border-destructive/40 p-3 text-sm text-destructive">
          <p>{searchError.message}</p>
          <Button type="button" variant="outline" size="sm" className="mt-2" disabled={loading}
            onClick={() => void runSearch(searchError.page, searchError.source)}>
            Retry jobs
          </Button>
        </div>
      )}
      {!searchError && !(loading && data.items.length === 0) && <div className="space-y-3">
        {data.items.length === 0 ? (source === "catalog" ? empty : null) ?? (
          <p className="rounded-lg border border-border p-6 text-center text-sm text-muted-foreground">
            {source === "jobspy"
              ? "No job board listings match these filters."
              : "No matching jobs found. Adjust your filters or run discovery sources."}
          </p>
        ) : (
          data.items.map((job) => "metadata_only" in job ? <MetadataJobCard key={job.id} job={job} /> : (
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
                <div className="flex flex-wrap items-center justify-end gap-2">
                  {job.source_remote && job.external_apply_url && (
                    <a href={job.external_apply_url} target="_blank" rel="noopener noreferrer"
                      className="text-sm font-medium text-primary underline">
                      {job.external_apply_url === job.canonical_url
                        ? `Apply on ${job.source_attribution} (unverified)` : "Apply (unverified link)"}
                    </a>
                  )}
                  {(job.source_board || job.source_remote) && job.canonical_url &&
                    job.external_apply_url !== job.canonical_url && (
                    <a href={job.canonical_url} target="_blank" rel="noopener noreferrer"
                      className="text-sm font-medium text-primary underline">
                      {job.source_remote ? `Open on ${job.source_attribution}` : "Open original posting"}
                    </a>
                  )}
                  <Button variant="outline" size="sm" onClick={() => void openDetail(job.id)}>
                    Inspect
                  </Button>
                </div>
              </div>
              <div className="mt-3 flex flex-wrap gap-1.5">
                <Badge variant={job.verification_status === "verified" ? "success" : "default"}>
                  {job.verification_status}
                </Badge>
                <BoardBadges job={job} />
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
      </div>}
      {!searchError && (data.page > 1 || data.total > data.page * data.page_size) && (
        <nav aria-label="Job result pages" className="flex justify-between gap-2">
          <Button type="button" size="sm" variant="outline"
            disabled={loading || data.page <= 1} onClick={() => void runSearch(data.page - 1)}>
            Previous
          </Button>
          <Button type="button" size="sm" variant="outline"
            disabled={loading || data.total <= data.page * data.page_size}
            onClick={() => void runSearch(data.page + 1)}>
            Next
          </Button>
        </nav>
      )}

      {!searchError && selected && ("metadata_only" in selected ? <MetadataJobCard job={selected} /> : (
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
          {selected.source_board && (
            <div className="flex flex-wrap gap-2">
              <BoardBadges job={selected} />
              {selected.verification_status === "unverified" && (
                <Badge variant="outline">Unverified listing</Badge>
              )}
            </div>
          )}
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
            {!selected.application_path_managed && (
              <span>Sources tracked: {selected.provenance.length}</span>
            )}
            <div className="flex flex-wrap items-center gap-3">
              {selected.source_remote && selected.external_apply_url && (
                <a href={selected.external_apply_url} target="_blank" rel="noopener noreferrer"
                  className="font-medium text-primary underline">Apply (unverified link)</a>
              )}
              {!selected.application_path_managed && <button
                type="button"
                onClick={() => void prepareApplication()}
                disabled={applicationBusy}
                className="rounded-md bg-primary px-3 py-2 font-medium text-primary-foreground disabled:opacity-60"
              >
                {applicationBusy ? "Starting…" : "Prepare application"}
              </button>}
              {selected.application_path_managed && !selected.application_path && selected.canonical_url &&
                selected.external_apply_url !== selected.canonical_url ? (
                <a
                  href={selected.canonical_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="font-medium text-primary underline"
                >
                  View original posting
                </a>
              ) : selected.application_path_managed && !selected.application_path ? (
                selected.external_apply_url ? null : <span role="status">Application path unavailable</span>
              ) : <a
                href={selected.application_path_managed
                  ? selected.application_path?.url
                  : selected.apply_url ?? selected.canonical_url}
                target="_blank"
                rel="noopener noreferrer"
                className="font-medium text-primary underline"
              >
                {selected.application_path_managed && selected.application_path
                  ? `Apply · Opens on ${selected.application_path.destination_label}`
                  : "View original posting"}
              </a>}
            </div>
          </div>
        </section>
      ))}
    </div>
  );
}
