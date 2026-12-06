"use client";

import { useAuth } from "@clerk/nextjs";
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
  recommendationsForApplyUrl,
  submitApplicationUrl,
} from "../api/client";
import type {
  AnswerBankItem,
  ApplicationDetail,
  ApplicationListItem,
} from "../types";

export function ApplicationsWorkspace() {
  const { getToken } = useAuth();
  const [apps, setApps] = useState<ApplicationListItem[]>([]);
  const [active, setActive] = useState<ApplicationDetail | null>(null);
  const [jobs, setJobs] = useState<{ job_id: string; title: string; company_name: string }[]>([]);
  const [selectedJobId, setSelectedJobId] = useState("");
  const [answerBank, setAnswerBank] = useState<AnswerBankItem[]>([]);
  const [draftAnswers, setDraftAnswers] = useState<Record<string, string>>({});
  const [declared, setDeclared] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const authFetch = useCallback(
    async (url: string, init?: RequestInit) => {
      const token = await getToken();
      const headers = new Headers(init?.headers);
      if (token) headers.set("Authorization", `Bearer ${token}`);
      if (init?.body && !headers.has("Content-Type")) {
        headers.set("Content-Type", "application/json");
      }
      return fetch(url, { ...init, headers });
    },
    [getToken],
  );

  const loadAll = useCallback(async () => {
    const [aRes, jRes, bRes] = await Promise.all([
      authFetch(applicationsListUrl()),
      authFetch(recommendationsForApplyUrl()),
      authFetch(answerBankUrl()),
    ]);
    if (aRes.ok) {
      const list = (await aRes.json()) as ApplicationListItem[];
      setApps(list);
      if (list[0] && !active) {
        const dRes = await authFetch(applicationDetailUrl(list[0].id));
        if (dRes.ok) {
          const detail = (await dRes.json()) as ApplicationDetail;
          setActive(detail);
        }
      }
    }
    if (jRes.ok) {
      const feed = await jRes.json();
      const items = (feed.items ?? []) as { job_id: string; title: string; company_name: string }[];
      setJobs(items);
      if (items[0] && !selectedJobId) setSelectedJobId(items[0].job_id);
    }
    if (bRes.ok) setAnswerBank(await bRes.json());
  }, [active, authFetch, selectedJobId]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  async function selectApp(id: string) {
    const res = await authFetch(applicationDetailUrl(id));
    if (res.ok) {
      const detail = (await res.json()) as ApplicationDetail;
      setActive(detail);
      setDeclared(false);
      const map: Record<string, string> = {};
      for (const q of detail.questions) {
        map[q.id] = q.confirmed_answer ?? q.proposed_answer ?? "";
      }
      setDraftAnswers(map);
    }
  }

  async function handleCreateDraft() {
    if (!selectedJobId) return;
    setBusy("create");
    const res = await authFetch(applicationsListUrl(), {
      method: "POST",
      body: JSON.stringify({ job_id: selectedJobId }),
    });
    if (res.ok) {
      const created = (await res.json()) as ApplicationDetail;
      setActive(created);
      await loadAll();
      setStatusMsg(`Created application draft for ${created.job_title}.`);
    }
    setBusy(null);
  }

  async function handlePrepare() {
    if (!active) return;
    setBusy("prepare");
    const res = await authFetch(prepareApplicationUrl(active.id), { method: "POST" });
    if (res.ok) {
      const data = await res.json();
      setActive(data.application);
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
      confirmed_answer: draftAnswers[q.id] ?? "",
      save_to_bank: false,
    }));
    const res = await authFetch(patchAnswersUrl(active.id), {
      method: "PATCH",
      body: JSON.stringify({ answers }),
    });
    if (res.ok) {
      setActive(await res.json());
      setStatusMsg("Saved screening answers.");
    }
    setBusy(null);
  }

  async function handleApprove() {
    if (!active || !declared) return;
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
      setStatusMsg(err?.error?.message ?? "Approval failed; confirm all required fields.");
    }
    setBusy(null);
  }

  async function handleSubmit(dryRun: boolean) {
    if (!active) return;
    setBusy(dryRun ? "dry-run" : "submit");
    const res = await authFetch(submitApplicationUrl(active.id), {
      method: "POST",
      body: JSON.stringify({ dry_run: dryRun }),
    });
    if (res.ok) {
      const data = await res.json();
      setActive(data.application);
      setStatusMsg(
        dryRun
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
    const res = await authFetch(cancelApplicationUrl(active.id), { method: "POST" });
    if (res.ok) {
      setActive(await res.json());
      setStatusMsg("Application cancelled.");
    }
    setBusy(null);
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-border bg-card p-5">
        <div>
          <h2 className="text-xl font-semibold text-foreground">Applications &amp; Controlled Automation</h2>
          <p className="text-sm text-muted-foreground">
            Read-only form inspection, evidence-backed screening answers, explicit approval, and isolated Playwright execution.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Select job to prepare"
            className="rounded-lg border border-border bg-background px-2.5 py-1.5 text-xs"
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
          <Button size="sm" onClick={handleCreateDraft} disabled={!selectedJobId || busy !== null}>
            + Prepare Application
          </Button>
        </div>
      </div>

      {statusMsg && (
        <div className="rounded-xl border border-border bg-secondary/40 px-4 py-2 text-xs text-foreground">
          {statusMsg}
        </div>
      )}

      {apps.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {apps.map((a) => (
            <button
              key={a.id}
              type="button"
              onClick={() => void selectApp(a.id)}
              className={`rounded-xl border px-3 py-1.5 text-xs font-medium ${
                active?.id === a.id
                  ? "border-primary bg-primary text-primary-foreground"
                  : "border-border bg-card text-foreground"
              }`}
            >
              {a.job_title} · {a.company_name} ({a.status})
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
                <Button size="sm" variant="outline" onClick={handlePrepare} disabled={busy !== null}>
                  {busy === "prepare" ? "Inspecting..." : "Inspect Form"}
                </Button>
                <Button size="sm" variant="ghost" onClick={handleCancel} disabled={busy !== null}>
                  Cancel
                </Button>
              </div>
            </div>

            <div className="text-xs text-muted-foreground">
              Destination:{" "}
              <a className="underline" href={active.destination_url} target="_blank" rel="noreferrer">
                {active.destination_url}
              </a>
            </div>

            {/* Screening Questions */}
            {active.questions.length > 0 ? (
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold uppercase text-muted-foreground">
                    Form Fields &amp; Screening Questions ({active.questions.length})
                  </span>
                  <Button size="sm" variant="outline" onClick={handleSaveAnswers} disabled={busy !== null}>
                    Save Answers
                  </Button>
                </div>
                {active.questions.map((q) => (
                  <div key={q.id} className="space-y-1.5 rounded-xl border border-border bg-background p-3 text-xs">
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
                      value={draftAnswers[q.id] ?? q.confirmed_answer ?? q.proposed_answer ?? ""}
                      onChange={(e) =>
                        setDraftAnswers((prev) => ({ ...prev, [q.id]: e.target.value }))
                      }
                    />
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-xs text-muted-foreground">
                Click <strong>Inspect Form</strong> to discover required fields and draft evidence-backed screening answers.
              </p>
            )}

            {/* Approval & Execution */}
            <div className="space-y-3 rounded-xl border border-border bg-background/60 p-4 text-xs">
              <label className="flex items-start gap-2">
                <input
                  type="checkbox"
                  checked={declared}
                  onChange={(e) => setDeclared(e.target.checked)}
                />
                <span>
                  I confirm all form values, screening answers, and attached documents are accurate and authorize HiristAI to submit this exact payload.
                </span>
              </label>
              <div className="flex flex-wrap gap-2">
                <Button
                  size="sm"
                  onClick={handleApprove}
                  disabled={!declared || active.status !== "AWAITING_APPROVAL" || busy !== null}
                >
                  Approve Payload
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => void handleSubmit(true)}
                  disabled={active.status !== "APPROVED" || busy !== null}
                >
                  Dry-Run
                </Button>
                <Button
                  size="sm"
                  onClick={() => void handleSubmit(false)}
                  disabled={active.status !== "APPROVED" || busy !== null}
                >
                  Submit Approved Application
                </Button>
              </div>
            </div>
          </div>

          {/* Right: Answer Bank & Receipt */}
          <div className="space-y-4">
            {active.confirmation_url && (
              <div className="rounded-2xl border border-border bg-card p-4 text-xs">
                <h4 className="font-semibold">Submission Receipt</h4>
                <p className="mt-1 break-all text-muted-foreground">{active.confirmation_url}</p>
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
          No applications prepared yet. Select a job above and click <strong>+ Prepare Application</strong>.
        </div>
      )}
    </div>
  );
}
