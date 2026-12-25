"use client";

import { answerValue, reviewState } from "../review";
import { useSearchParams } from "next/navigation";
import {
  resumesListUrl,
  resumeVersionsUrl,
} from "@/features/resume-studio/api/client";
import type {
  ResumeListItem,
  ResumeVersion,
} from "@/features/resume-studio/types";
import { applicationEventsUrl } from "../api/client";
import { useUnsavedChanges } from "@/lib/use-workspace-state";
import Link from "next/link";
import { workspaceLink, routes } from "@/config/workspaces";
import { useJobSelection } from "@/lib/use-job-selection";
import { useWorkspaceApi } from "@/lib/use-workspace-api";
import { RequestNotice } from "@/components/request-notice";
import { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  answerBankUrl,
  applicationDetailUrl,
  applicationsListUrl,
  approveApplicationUrl,
  cancelApplicationUrl,
  patchAnswersUrl,
  prepareApplicationUrl,
  submitApplicationUrl,
} from "../api/client";
import type {
  AnswerBankItem,
  ApplicationDetail,
  ApplicationListItem,
} from "../types";

export function ApplicationsWorkspace() {
  const { authFetch, problem, setProblem } = useWorkspaceApi();
  const [apps, setApps] = useState<ApplicationListItem[]>([]);
  const [active, setActive] = useState<ApplicationDetail | null>(null);
  const { jobs, selectedJobId, setSelectedJobId } = useJobSelection(authFetch);
  const [answerBank, setAnswerBank] = useState<AnswerBankItem[]>([]);
  const [draftAnswers, setDraftAnswers] = useState<Record<string, string>>({});
  const [declared, setDeclared] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const params = useSearchParams();
  const target = params.get("application");
  const targetJob = params.get("job");
  const [library, setLibrary] = useState<ResumeListItem[]>([]);
  const [chosen, setResume] = useState<string | null>(null);
  const resume =
    chosen ?? library.find((r) => r.id === params.get("resume"))?.id ?? "";
  const [versions, setVersions] = useState<ResumeVersion[]>([]);
  const [version, setVersion] = useState("");
  const approved = versions.filter(
    (v) => v.resume_id === resume && v.is_approved,
  );
  const selectedVersion = approved.find((v) => v.id === version);
  useEffect(() => {
    let current = true;
    setVersion("");
    setVersions([]);
    if (!resume) return;
    void (async () => {
      const res = await authFetch(resumeVersionsUrl(resume));
      if (!res.ok) return;
      const list: ResumeVersion[] = await res.json();
      if (current) {
        setVersions(list);
        const latest = library.find((r) => r.id === resume)?.current_version_id;
        setVersion(
          list.find((v) => v.id === latest && v.is_approved)?.id ?? "",
        );
      }
    })();
    return () => {
      current = false;
    };
  }, [authFetch, resume, library]);
  const [events, setEvents] = useState<
    { id: string; to_status: string; created_at: string }[] | null
  >(null);
  const [loaded, setLoaded] = useState(false);
  const { changed, canApprove, canExecute } = reviewState(
    active?.status ?? "",
    active?.questions ?? [],
    draftAnswers,
    declared,
  );
  useUnsavedChanges(changed);
  const editable =
    !!active &&
    ["NEEDS_INPUT", "AWAITING_APPROVAL", "APPROVED"].includes(active.status);
  const existing = apps.find((a) => a.job_id === selectedJobId);
  const loadAll = useCallback(async () => {
    const [aRes, bRes, rRes] = await Promise.all([
      authFetch(applicationsListUrl()),

      authFetch(answerBankUrl()),
      authFetch(resumesListUrl()),
    ]);
    if (aRes.ok) {
      const list = (await aRes.json()) as ApplicationListItem[];
      setApps(list);
    }

    if (bRes.ok) setAnswerBank(await bRes.json());
    if (rRes.ok) setLibrary(await rRes.json());
    setLoaded(true);
  }, [authFetch]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const selectedId =
    target ??
    (targetJob ? apps.find((a) => a.job_id === targetJob)?.id : apps[0]?.id);
  useEffect(() => {
    let current = true;
    setActive(null);
    setDeclared(false);
    setDraftAnswers({});
    setEvents(null);
    if (!selectedId) return;
    void (async () => {
      const res = await authFetch(
        applicationDetailUrl(encodeURIComponent(selectedId)),
      );
      if (res.ok) {
        const detail = await res.json();
        if (current) setActive(detail);
      }
    })();
    return () => {
      current = false;
    };
  }, [selectedId, authFetch]);
  useEffect(() => {
    if (!active) return;
    let current = true;
    void (async () => {
      const res = await authFetch(applicationEventsUrl(active.id));
      if (res.ok) {
        const list = await res.json();
        if (current) setEvents(list);
      } else if (current) setEvents([]);
    })();
    setApps((list) =>
      list.map((a) =>
        a.id === active.id ? { ...a, status: active.status } : a,
      ),
    );
    return () => {
      current = false;
    };
  }, [active, authFetch]);
  function selectApp(id: string) {
    if (id === selectedId) return;
    if (
      changed &&
      !window.confirm("Discard unsaved answers and switch applications?")
    )
      return;
    setStatusMsg(null);
    window.history.pushState(
      null,
      "",
      workspaceLink("applications", { application: id }),
    );
  }
  async function handleCreateDraft() {
    if (!selectedJobId || changed) return;
    if (existing) {
      selectApp(existing.id);
      return;
    }
    if (resume && !selectedVersion) return;
    setBusy("create");
    const res = await authFetch(applicationsListUrl(), {
      method: "POST",
      body: JSON.stringify({
        job_id: selectedJobId,
        resume_id: resume || undefined,
        resume_version_id: selectedVersion?.id,
      }),
    });
    if (res.ok) {
      const created = (await res.json()) as ApplicationDetail;
      selectApp(created.id);
      setApps((list) => [created, ...list.filter((a) => a.id !== created.id)]);
      setStatusMsg(
        resume &&
          !created.documents.some(
            (d) =>
              d.document_type === "resume" &&
              d.resume_version_id === selectedVersion?.id,
          )
          ? "No exported, approved résumé was attached. Review the draft before proceeding."
          : "Draft ready for inspection.",
      );
    }
    setBusy(null);
  }

  async function handlePrepare() {
    if (!active) return;
    setBusy("prepare");
    const res = await authFetch(prepareApplicationUrl(active.id), {
      method: "POST",
    });
    if (res.ok) {
      const data = await res.json();
      setActive(data.application);
      setDeclared(false);
      const map: Record<string, string> = {};
      for (const q of data.application.questions) {
        map[q.id] = q.confirmed_answer ?? q.proposed_answer ?? "";
      }
      setDraftAnswers(map);
      setStatusMsg(`Form inspection finished (${data.application.status}).`);
    }
    setBusy(null);
  }

  async function handleSaveAnswers() {
    if (!active || active.questions.length === 0) return;
    setBusy("answers");
    const answers = active.questions.map((q) => ({
      question_id: q.id,
      confirmed_answer: answerValue(q, draftAnswers),
      save_to_bank: false,
    }));
    const res = await authFetch(patchAnswersUrl(active.id), {
      method: "PATCH",
      body: JSON.stringify({ answers }),
    });
    if (res.ok) {
      setActive(await res.json());
      setDraftAnswers({});
      setDeclared(false);
      setStatusMsg(
        "Saved screening answers. Review the updated values before approval.",
      );
    }
    setBusy(null);
  }

  async function handleApprove() {
    if (!active || !canApprove) return;
    setBusy("approve");
    const res = await authFetch(approveApplicationUrl(active.id), {
      method: "POST",
      body: JSON.stringify({ declarations_accepted: true }),
    });
    if (res.ok) {
      setActive(await res.json());
      setStatusMsg("Application approved for controlled execution.");
    } else {
      const err = await res.json().catch(() => ({}));
      setStatusMsg(
        err?.error?.message ?? "Approval failed. Confirm all required fields.",
      );
    }
    setBusy(null);
  }

  async function handleSubmit(dryRun: boolean) {
    if (!active || !canExecute) return;
    setBusy(dryRun ? "dry-run" : "submit");
    const res = await authFetch(submitApplicationUrl(active.id), {
      method: "POST",
      body: JSON.stringify({ dry_run: dryRun }),
    });
    if (res.ok) {
      const data = await res.json();
      setActive(data.application);
      setStatusMsg(
        data.run.status === "dry_run"
          ? "Dry-run completed safely (no submission transmitted)."
          : `Submission result: ${data.application.status}`,
      );
    } else {
      setStatusMsg(`Submission blocked (HTTP ${res.status}).`);
    }
    setBusy(null);
  }

  async function handleCancel() {
    if (!active) return;
    setBusy("cancel");
    const res = await authFetch(cancelApplicationUrl(active.id), {
      method: "POST",
    });
    if (res.ok) {
      setActive(await res.json());
      setStatusMsg("Application cancelled.");
    }
    setBusy(null);
  }

  return (
    <div className="space-y-6">
      <RequestNotice message={problem} dismiss={() => setProblem("")} />
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-border bg-card p-5">
        <div>
          <h1>Applications</h1>
          <p className="text-sm text-muted-foreground">
            Choose a job and document, inspect the form, then review and approve
            each application.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Select job to prepare"
            className="w-full md:w-auto md:max-w-sm"
            value={selectedJobId}
            onChange={(e) => setSelectedJobId(e.target.value)}
          >
            <option value="">Select a recommended job...</option>
            {jobs.map((j) => (
              <option key={j.job_id} value={j.job_id}>
                {j.title} — {j.company_name}
              </option>
            ))}
          </select>
          {!existing && (
            <select
              className="ws-field"
              aria-label="Résumé for new draft"
              value={resume}
              onChange={(e) => setResume(e.target.value)}
            >
              <option value="">No résumé selected</option>
              {library.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.title}
                </option>
              ))}
            </select>
          )}
          {!existing && resume && (
            <select
              aria-label="Approved version"
              value={version}
              onChange={(e) => setVersion(e.target.value)}
            >
              <option value="">
                {approved.length
                  ? "Select approved version"
                  : "No approved version selected"}
              </option>
              {approved.map((v) => (
                <option key={v.id} value={v.id}>
                  Approved v{v.version_number} ·{" "}
                  {new Date(v.created_at).toLocaleDateString()}
                </option>
              ))}
            </select>
          )}
          <Button
            size="sm"
            onClick={handleCreateDraft}
            disabled={
              (!existing && !!resume && !selectedVersion) ||
              !loaded ||
              changed ||
              !selectedJobId ||
              !jobs.some((j) => j.job_id === selectedJobId) ||
              busy !== null
            }
          >
            {existing ? "Open application" : "Prepare application"}
          </Button>
        </div>
      </div>

      {!existing && resume && (
        <p role="status" className="text-sm">
          Choose an approved version and make sure you have exported it. Only
          exported versions can be attached when creating a draft.
        </p>
      )}
      <div className="flex flex-wrap gap-4 text-sm underline">
        <Link href={workspaceLink("resumes", { job: selectedJobId })}>
          Approve & export a résumé
        </Link>
        <Link href={routes.matches}>See recommendations</Link>
        <Link
          href={
            active?.status === "SUBMITTED"
              ? workspaceLink("tracker", { application: active.id })
              : routes.tracker
          }
        >
          Open tracker
        </Link>
      </div>
      {statusMsg && (
        <div
          role="status"
          className="rounded-xl border border-border bg-secondary/40 px-4 py-2 text-xs text-foreground"
        >
          {statusMsg}
        </div>
      )}

      {apps.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {apps.map((a) => (
            <button
              key={a.id}
              type="button"
              aria-pressed={active?.id === a.id}
              disabled={!!busy}
              onClick={() => void selectApp(a.id)}
              className={`rounded-xl border px-3 py-1.5 text-xs font-medium ${
                active?.id === a.id
                  ? "border-primary bg-primary text-primary-foreground"
                  : "border-border bg-card text-foreground"
              }`}
            >
              {a.job_title} · {a.company_name} ({a.status.replaceAll("_", " ")})
            </button>
          ))}
        </div>
      )}

      {active ? (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="space-y-4 rounded-2xl border border-border bg-card p-5 lg:col-span-2">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-3">
              <div>
                <h3 className="text-base font-semibold">{active.job_title}</h3>
                <p className="text-xs text-muted-foreground">
                  {active.company_name} · ATS: {active.ats_platform} · Status:{" "}
                  <strong>{active.status}</strong>
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <Button
                  size="sm"
                  variant="outline"
                  onClick={handlePrepare}
                  disabled={
                    changed ||
                    busy !== null ||
                    ![
                      "DRAFT",
                      "NEEDS_INPUT",
                      "FAILED",
                      "MANUAL_ACTION_REQUIRED",
                      "EXPIRED",
                    ].includes(active.status)
                  }
                >
                  {busy === "prepare" ? "Inspecting..." : "Inspect Form"}
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => {
                    if (window.confirm("Cancel this application?"))
                      void handleCancel();
                  }}
                  disabled={
                    changed ||
                    busy !== null ||
                    [
                      "SUBMITTED",
                      "CANCELLED",
                      "SUBMITTING",
                      "SUBMISSION_UNCERTAIN",
                    ].includes(active.status)
                  }
                >
                  Cancel
                </Button>
              </div>
            </div>

            <div className="text-xs text-muted-foreground">
              Destination:{" "}
              <a
                className="underline"
                href={active.destination_url}
                target="_blank"
                rel="noreferrer"
              >
                {active.destination_url}
              </a>
            </div>

            <p className="text-sm">
              Documents ·{" "}
              {active.documents
                .map(
                  (d) =>
                    d.document_type.replaceAll("_", " ") +
                    (d.resume_version_id
                      ? " (version " + d.resume_version_id.slice(0, 8) + ")"
                      : ""),
                )
                .join(", ") || "None attached"}
            </p>
            {changed && (
              <p
                role="status"
                className="rounded-lg bg-warning-bg p-3 text-sm text-warning"
              >
                Save your answers before approving or submitting.
              </p>
            )}
            {active.status === "SUBMISSION_UNCERTAIN" && (
              <p role="alert">
                Verify the employer’s confirmation before taking further action.
                Do not resubmit.
              </p>
            )}
            {/* Screening Questions */}
            {active.questions.length > 0 ? (
              <div className="space-y-3">
                <div className="flex flex-wrap gap-2 items-center justify-between">
                  <span className="text-xs font-semibold uppercase text-muted-foreground">
                    Form Fields &amp; Screening Questions (
                    {active.questions.length})
                  </span>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={handleSaveAnswers}
                    disabled={!editable || busy !== null}
                  >
                    Save Answers
                  </Button>
                </div>
                {active.questions.map((q) => (
                  <div
                    key={q.id}
                    className="space-y-1.5 rounded-xl border border-border bg-background p-3 text-xs"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-medium text-foreground">
                        {q.label} {q.required ? "*" : ""}
                      </span>
                      <span className="rounded bg-secondary px-2 py-0.5 text-[11px]">
                        {q.answer_source} {q.is_confirmed ? "✓" : "Needs input"}
                      </span>
                    </div>
                    <input
                      className="w-full rounded border border-border bg-card px-2.5 py-1.5 text-xs"
                      aria-label={q.label}
                      disabled={!editable || !!busy}
                      value={answerValue(q, draftAnswers)}
                      onChange={(e) => {
                        setDeclared(false);
                        setDraftAnswers((prev) => ({
                          ...prev,
                          [q.id]: e.target.value,
                        }));
                      }}
                    />
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-xs text-muted-foreground">
                {active.status === "DRAFT"
                  ? "Inspect the form to review required answers."
                  : "No screening questions for this application."}
              </p>
            )}

            {/* Approval & Execution */}
            <div className="space-y-3 rounded-xl border border-border bg-background/60 p-4 text-xs">
              <label className="flex items-start gap-2">
                <input
                  type="checkbox"
                  disabled={
                    changed || !!busy || active.status !== "AWAITING_APPROVAL"
                  }
                  checked={declared}
                  onChange={(e) => setDeclared(e.target.checked)}
                />
                <span>
                  I confirm all form values, screening answers, and attached
                  documents are accurate and authorize HiristAI to submit this
                  exact payload.
                </span>
              </label>
              <div className="flex flex-wrap gap-2">
                <Button
                  size="sm"
                  onClick={handleApprove}
                  disabled={!canApprove || busy !== null}
                >
                  Approve Payload
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => void handleSubmit(true)}
                  disabled={!canExecute || busy !== null}
                >
                  Dry-Run
                </Button>
                <Button
                  size="sm"
                  onClick={() => {
                    if (
                      window.confirm(
                        `Submit the approved application to ${active.company_name}?`,
                      )
                    )
                      void handleSubmit(false);
                  }}
                  disabled={!canExecute || busy !== null}
                >
                  Submit Approved Application
                </Button>
              </div>
            </div>
          </div>

          {/* Right: Answer Bank & Receipt */}
          <div className="space-y-4">
            <section className="ws-panel">
              <h2 className="mb-3 font-semibold">Progress</h2>
              <ol className="space-y-3 border-l border-border pl-4 text-sm">
                {!events ? (
                  <li>Loading activity…</li>
                ) : events.length === 0 ? (
                  <li>
                    {active.status.replaceAll("_", " ")} ·{" "}
                    {new Date(active.updated_at).toLocaleString()}
                  </li>
                ) : (
                  events.map((event) => (
                    <li key={event.id}>
                      <strong>{event.to_status.replaceAll("_", " ")}</strong>
                      <div className="text-xs text-muted-foreground">
                        {new Date(event.created_at).toLocaleString()}
                      </div>
                    </li>
                  ))
                )}
              </ol>
            </section>
            {active.confirmation_url && (
              <div className="rounded-2xl border border-border bg-card p-4 text-xs">
                <h4 className="font-semibold">Submission Receipt</h4>
                <p className="mt-1 break-all text-muted-foreground">
                  {active.confirmation_url}
                </p>
              </div>
            )}
            <div className="rounded-2xl border border-border bg-card p-4 text-xs">
              <h4 className="font-semibold uppercase text-muted-foreground">
                Reusable Answer Bank ({answerBank.length})
              </h4>
              <div className="mt-2 space-y-2">
                {answerBank.map((b) => (
                  <div key={b.id} className="rounded border border-border p-2">
                    <div className="font-medium">{b.canonical_key}</div>
                    <div className="text-muted-foreground">{b.answer_text}</div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      ) : (
        <div className="rounded-2xl border border-dashed border-border p-10 text-center text-sm text-muted-foreground">
          {problem
            ? "Unable to open the selection."
            : !loaded || selectedId
              ? "Loading application…"
              : "Select a job above to prepare an application."}
        </div>
      )}
    </div>
  );
}
