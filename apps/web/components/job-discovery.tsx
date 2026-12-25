"use client";
import { useEffect, useRef, useState } from "react";
import { useAuth } from "@clerk/nextjs";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import Form from "next/form";
import { Sheet, SheetContent, SheetTitle, SheetDescription } from "./ui/sheet";
import { ResultPages } from "./workspace";
import { WorkspaceFilters } from "./workspace-filters";
import { routes, workspaceLink } from "@/config/workspaces";
import {
  options,
  labels,
  sources,
  catalogLink,
  type JobFilters,
} from "@/lib/job-filters";
import { changeQuery } from "@/lib/use-workspace-state";
import { requestErrorMessage, requireOk } from "@/lib/request-error";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";
import { Card } from "./ui/card";
import { Input, Select } from "./ui/input";
import {
  jobDetailUrl,
  type JobDetail,
  type JobSearchResponse,
  type JobSummary,
  type MetadataJob,
} from "@/lib/jobs";

const BOARD_LABELS = {
  linkedin: "LinkedIn India",
  naukri: "Naukri",
  indeed: "Indeed India",
  glassdoor: "Glassdoor India",
  bayt: "Bayt India",
};

function BoardBadges({ job }: { job: JobSummary }) {
  if (job.source_remote)
    return <Badge variant="outline">{job.source_attribution}</Badge>;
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
          {job.company_name}
          {job.location_raw && ` • ${job.location_raw}`}
        </p>
      </div>
      <a
        href={job.apply_url}
        target="_blank"
        rel="noopener noreferrer"
        className="text-sm font-medium text-primary underline"
      >
        Apply
      </a>
    </Card>
  );
}

function Choice({
  name,
  label,
  value,
}: {
  name: keyof typeof options;
  label: string;
  value: string;
}) {
  return (
    <label className="grid gap-1">
      {label}
      <Select name={name} defaultValue={value}>
        <option value="">{name === "sort" ? "Default order" : "Any"}</option>
        {options[name].map((v) => (
          <option key={v} value={v}>
            {labels[v] ||
              (v[0]?.toUpperCase() + v.slice(1)).replaceAll("_", " ")}
          </option>
        ))}
      </Select>
    </label>
  );
}

export function JobDiscovery({
  criteria,
  initial: data,
  initialError,
}: {
  criteria: JobFilters;
  initial?: JobSearchResponse;
  initialError?: string;
}) {
  const { page, roles, source, filters } = criteria;
  const pageLink = (n: number) => catalogLink({ ...criteria, page: n });
  const trigger = useRef<HTMLButtonElement | null>(null);
  const chips = [
    ...Object.entries(filters).map(([key, v]) => ({
      key,
      value:
        key === "q" || key === "skill"
          ? v
          : (labels[v] ?? v.replaceAll("_", " ")),
      href: catalogLink({
        ...criteria,
        page: 1,
        filters: Object.fromEntries(
          Object.entries(filters).filter(([k]) => k !== key),
        ),
      }),
    })),
    ...roles.map((value) => ({
      key: "role-" + value,
      value,
      href: catalogLink({
        ...criteria,
        page: 1,
        roles: roles.filter((r) => r !== value),
      }),
    })),
  ];
  return (
    <div className="grid items-start gap-6 md:grid-cols-[14rem_minmax(0,1fr)]">
      <nav
        aria-label="Listing source"
        className="col-span-full flex flex-wrap gap-1"
      >
        {(Object.keys(sources) as (keyof typeof sources)[]).map((id) => (
          <Link
            prefetch={false}
            key={id}
            className="ws-nav"
            aria-current={source === id ? "page" : undefined}
            href={catalogLink({ ...criteria, source: id, page: 1 })}
          >
            {sources[id]}
          </Link>
        ))}
      </nav>
      <Form key={pageLink(1)} action={routes.jobs} className="contents">
        <div className="ws-actions col-span-full flex gap-2">
          <Input
            name="q"
            defaultValue={filters.q}
            maxLength={200}
            placeholder="Role, company or keyword"
            aria-label="Search jobs"
          />
          <Button type="submit">Search</Button>
        </div>
        <WorkspaceFilters>
          <div className="mt-4 grid gap-3 text-xs font-medium">
            {(
              [
                "sort",
                "region",
                "remote_type",
                "seniority",
                "employment_type",
              ] as const
            ).map((key, i) => (
              <Choice
                key={key}
                name={key}
                label={
                  ["Sort by", "Region", "Work mode", "Seniority", "Employment"][
                    i
                  ]!
                }
                value={filters[key] ?? ""}
              />
            ))}
            <label className="grid gap-1">
              Skill
              <Input name="skill" maxLength={64} defaultValue={filters.skill} />
            </label>
            {roles.map((role) => (
              <input key={role} type="hidden" name="role" value={role} />
            ))}
            <input type="hidden" name="source" value={source} />
            <Button size="sm" type="submit">
              Apply filters
            </Button>
            <Link
              className="text-center underline"
              href={catalogLink({ source, roles: [], filters: {}, page: 1 })}
            >
              Reset filters
            </Link>
          </div>
        </WorkspaceFilters>
      </Form>
      <div className="space-y-4">
        {chips.length > 0 && (
          <div className="flex flex-wrap gap-2">
            {chips.map((c) => (
              <Link
                prefetch={false}
                key={c.key}
                aria-label={"Remove " + c.value}
                href={c.href}
                className="rounded-full bg-accent-soft px-3 py-2 text-xs font-medium"
              >
                {c.value} ×
              </Link>
            ))}
          </div>
        )}
        {!data ? (
          <p role="alert" className="ws-panel">
            {initialError}{" "}
            <a href={pageLink(page)} className="underline">
              Retry jobs
            </a>
          </p>
        ) : (
          <>
            <p role="status" className="text-sm text-muted-foreground">
              {data.total.toLocaleString()} openings
            </p>
            {!data.items.length ? (
              <p className="ws-panel">
                No matching jobs found. Adjust your filters or choose a
                different source.
              </p>
            ) : (
              <div className="space-y-3">
                {data.items.map((job) =>
                  "metadata_only" in job ? (
                    <MetadataJobCard key={job.id} job={job} />
                  ) : (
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
                            {job.remote_type !== "unknown"
                              ? ` • ${job.remote_type}`
                              : ""}
                          </p>
                        </div>
                        <div className="flex shrink-0 flex-wrap items-center justify-end gap-2 max-w-[45%]">
                          {job.source_remote && job.external_apply_url && (
                            <a
                              href={job.external_apply_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="text-sm font-medium text-primary underline"
                            >
                              {job.external_apply_url === job.canonical_url
                                ? `Apply on ${job.source_attribution} (unverified)`
                                : "Apply (unverified link)"}
                            </a>
                          )}
                          {(job.source_board || job.source_remote) &&
                            job.canonical_url &&
                            job.external_apply_url !== job.canonical_url && (
                              <a
                                href={job.canonical_url}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="text-sm font-medium text-primary underline"
                              >
                                {job.source_remote
                                  ? `Open on ${job.source_attribution}`
                                  : "Open original posting"}
                              </a>
                            )}
                          <Button
                            variant="outline"
                            size="sm"
                            className="ws-action"
                            onClick={(e) => {
                              trigger.current = e.currentTarget;
                              changeQuery({ job: job.id });
                            }}
                          >
                            View job
                          </Button>
                        </div>
                      </div>
                      <div className="mt-3 flex flex-wrap gap-1.5">
                        <Badge
                          variant={
                            job.verification_status === "verified"
                              ? "success"
                              : "default"
                          }
                        >
                          {job.verification_status}
                        </Badge>
                        <BoardBadges job={job} />
                        {job.ghost_risk_score > 0 && (
                          <Badge variant="warning">
                            Stale/risk signal:{" "}
                            {Math.round(job.ghost_risk_score * 100)}%
                          </Badge>
                        )}
                        {job.skills.slice(0, 6).map((skill) => (
                          <Badge key={skill} variant="outline">
                            {skill}
                          </Badge>
                        ))}
                      </div>
                    </Card>
                  ),
                )}
              </div>
            )}
            <ResultPages
              page={page}
              total={data.total}
              pageSize={data.page_size}
              href={pageLink}
            />
          </>
        )}
      </div>
      <OpeningDetails trigger={trigger} />
    </div>
  );
}
function OpeningDetails({
  trigger,
}: {
  trigger: React.RefObject<HTMLButtonElement | null>;
}) {
  const { getToken } = useAuth();
  const id = useSearchParams().get("job");
  const [selected, setSelected] = useState<JobDetail | MetadataJob | null>(
    null,
  );
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    setSelected(null);
    setError("");
    if (!id) return;
    const controller = new AbortController();
    void (async () => {
      try {
        const token = await getToken();
        const res = await fetch(jobDetailUrl(encodeURIComponent(id)), {
          headers: { Authorization: "Bearer " + token },
          cache: "no-store",
          signal: controller.signal,
        });
        requireOk(res, "Could not load job details.");
        const job = await res.json();
        if (!controller.signal.aborted) setSelected(job);
      } catch (err) {
        if (!controller.signal.aborted)
          setError(requestErrorMessage(err, "Could not load job details."));
      }
    })();
    return () => controller.abort();
  }, [id, getToken, attempt]);
  return (
    <Sheet
      open={!!id}
      onOpenChange={(v) => {
        if (!v) changeQuery({ job: "" }, true);
      }}
    >
      <SheetContent
        closeLabel="Close job"
        onCloseAutoFocus={(e) => {
          if (trigger.current?.isConnected) {
            e.preventDefault();
            trigger.current.focus();
          }
        }}
        className="fixed inset-y-0 right-0 z-50 w-[min(36rem,100%)] space-y-5 overflow-y-auto bg-background p-6 [overflow-wrap:anywhere]"
      >
        <SheetTitle className="heading-sub pr-10">
          {selected?.title ?? "Job details"}
        </SheetTitle>
        <SheetDescription>
          {selected?.company_name ??
            (error ? "Opening unavailable" : "Loading opening…")}
        </SheetDescription>
        {error && (
          <p role="alert">
            {error}{" "}
            <button
              className="underline"
              onClick={() => setAttempt((v) => v + 1)}
            >
              Retry
            </button>
          </p>
        )}
        {selected &&
          ("metadata_only" in selected ? (
            <MetadataJobCard job={selected} />
          ) : (
            <>
              <p>{selected.location_raw ?? selected.region}</p>
              {!selected.application_path_managed && (
                <div className="flex flex-wrap gap-2">
                  <Button size="sm" asChild>
                    <Link
                      href={workspaceLink("applications", { job: selected.id })}
                    >
                      Prepare application
                    </Link>
                  </Button>
                  <Button size="sm" variant="outline" asChild>
                    <Link href={workspaceLink("resumes", { job: selected.id })}>
                      Tailor résumé
                    </Link>
                  </Button>
                  <Button size="sm" variant="outline" asChild>
                    <Link href={workspaceLink("matches", { job: selected.id })}>
                      Check fit
                    </Link>
                  </Button>
                </div>
              )}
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
                  <p className="font-medium">
                    Explainable risk signals (advisory only):
                  </p>
                  {selected.ghost_risk_signals.map((sig) => (
                    <p key={sig.code}>• {sig.explanation}</p>
                  ))}
                </div>
              )}
              <div className="text-sm whitespace-pre-wrap leading-relaxed ">
                {selected.description_text}
              </div>
              <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-border text-xs text-muted-foreground">
                {!selected.application_path_managed && (
                  <span>Sources tracked: {selected.provenance.length}</span>
                )}
                <div className="flex flex-wrap items-center gap-3">
                  {selected.source_remote && selected.external_apply_url && (
                    <a
                      href={selected.external_apply_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="font-medium text-primary underline"
                    >
                      Apply (unverified link)
                    </a>
                  )}

                  {selected.application_path_managed &&
                  !selected.application_path &&
                  selected.canonical_url &&
                  selected.external_apply_url !== selected.canonical_url ? (
                    <a
                      href={selected.canonical_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="font-medium text-primary underline"
                    >
                      View original posting
                    </a>
                  ) : selected.application_path_managed &&
                    !selected.application_path ? (
                    selected.external_apply_url ? null : (
                      <span role="status">Application path unavailable</span>
                    )
                  ) : (
                    <a
                      href={
                        selected.application_path_managed
                          ? selected.application_path?.url
                          : (selected.apply_url ?? selected.canonical_url)
                      }
                      target="_blank"
                      rel="noopener noreferrer"
                      className="font-medium text-primary underline"
                    >
                      {selected.application_path_managed &&
                      selected.application_path
                        ? `Apply · Opens on ${selected.application_path.destination_label}`
                        : "View original posting"}
                    </a>
                  )}
                </div>
              </div>
            </>
          ))}
      </SheetContent>
    </Sheet>
  );
}
