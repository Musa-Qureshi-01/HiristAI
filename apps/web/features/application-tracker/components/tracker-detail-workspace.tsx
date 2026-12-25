"use client";

import Link from "next/link";
import {routes,workspaceLink} from "@/config/workspaces";
import {useWorkspaceApi} from "@/lib/use-workspace-api";
import {RequestNotice} from "@/components/request-notice";
import { AlertTriangle, ArrowLeft, Calendar, FileText, Mail } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { trackerDetailUrl, trackerNotesUrl, trackerTransitionUrl } from "../api/client";
import { RECRUITMENT_STAGES } from "./tracker-workspace";

type DetailData = {application_id:string|null;
  id: string;
  company_name: string;
  job_title: string;
  provenance: string;
  outcome_stage: string;
  source_url: string;
  applied_at: string;
  version_lock: number;
  is_uncertain_submission: boolean;
  notes: { id: string; content: string; created_at: string }[];
  timeline: { id: string; actor_type: string; title: string; detail: string; created_at: string }[];
  interviews: { id: string; title: string; starts_at: string; status: string; meeting_url: string }[];
  assessments: { id: string; title: string; deadline_at: string | null; status: string }[];
  responses: { classification_id: string; category: string; subject: string; confidence: number }[];
};

export function TrackerDetailWorkspace({ trackingId }: { trackingId: string }) {
  const {authFetch,problem,setProblem}=useWorkspaceApi();
  const [detail, setDetail] = useState<DetailData | null>(null);
  const [noteText, setNoteText] = useState("");
  const [msg, setMsg] = useState("");



  const load = useCallback(async () => {
    const res = await authFetch(trackerDetailUrl(trackingId));
    if (res.ok) setDetail(await res.json());
  }, [authFetch, trackingId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleStage(toStage: string) {
    if (!detail) return;
    const res = await authFetch(trackerTransitionUrl(detail.id), {
      method: "POST",
      body: JSON.stringify({ to_stage: toStage, expected_version: detail.version_lock }),
    });
    if (res.ok) {
      setMsg(`Updated stage to ${toStage}.`);
      await load();
    }
  }

  async function handleAddNote(e: React.FormEvent) {
    e.preventDefault();
    if (!detail || !noteText.trim()) return;
    const res = await authFetch(trackerNotesUrl(detail.id), {
      method: "POST",
      body: JSON.stringify({ content: noteText }),
    });
    if (res.ok) {
      setNoteText("");
      await load();
    }
  }

  if (!detail&&problem)return <div role="alert" className="ws-panel">{problem} <Link className="underline" href={routes.tracker}>Return to tracker</Link></div>;if(!detail){
    return <div className="py-10 text-sm text-muted-foreground">Loading application details...</div>;
  }

  return (
    <div className="space-y-6">
<RequestNotice message={problem} dismiss={()=>setProblem("")}/>
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-border pb-4">
        <div>
          <Link href={routes.tracker} className="inline-flex items-center gap-1 text-xs text-primary underline">
            <ArrowLeft className="h-3.5 w-3.5" /> Back to Tracker
          </Link>
          <h1 className="mt-1 font-display text-3xl text-foreground">
            {detail.company_name} — {detail.job_title}
          </h1>
          <p className="text-xs text-muted-foreground">
            Provenance: {detail.provenance} · Applied {new Date(detail.applied_at).toLocaleDateString()}
          </p>
        </div>
        <select
          aria-label="Recruitment stage"
          value={detail.outcome_stage}
          onChange={(e) => void handleStage(e.target.value)}
          className="rounded-lg border border-border bg-card px-3 py-1.5 text-xs font-semibold"
        >
          {RECRUITMENT_STAGES.map((st) => (
            <option key={st} value={st}>{st}</option>
          ))}
        </select>
      </div>

      <nav className="flex flex-wrap gap-4 text-sm underline" aria-label="Related activity">{detail.application_id&&<Link href={workspaceLink("applications",{application:detail.application_id})}>Application</Link>}<Link href={workspaceLink("interviews",{tracking:trackingId})}>Schedule interview</Link><Link href={workspaceLink("followups",{tracking:trackingId})}>Follow-ups</Link><Link href={routes.responses}>Review responses</Link></nav>
 {detail.is_uncertain_submission && (
        <div className="flex items-center gap-2 rounded-xl border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-amber-900">
          <AlertTriangle className="h-4 w-4" />
          This application had an unconfirmed submission (`SUBMISSION_UNCERTAIN`). Confirm externally before relying on it.
        </div>
      )}

      {msg && <div className="rounded-xl bg-primary/10 px-4 py-2 text-xs">{msg}</div>}

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="space-y-4">
          <section className="rounded-2xl border border-border bg-card p-5 space-y-2 text-xs">
            <h2 className="flex items-center gap-1.5 font-semibold"><Calendar className="h-4 w-4 text-primary" /> Interviews &amp; Assessments</h2>
            {detail.interviews.map((iv) => (
              <div key={iv.id} className="rounded-lg border border-border bg-background p-2.5">
                <div className="font-medium">{iv.title} ({iv.status})</div>
                <div className="text-muted-foreground">{new Date(iv.starts_at).toLocaleString()}</div>
              </div>
            ))}
            {detail.assessments.map((a) => (
              <div key={a.id} className="rounded-lg border border-border bg-background p-2.5">
                <div className="font-medium">{a.title} ({a.status})</div>
              </div>
            ))}
            {detail.interviews.length === 0 && detail.assessments.length === 0 && (
              <p className="text-muted-foreground">No interviews or assessments linked yet.</p>
            )}
          </section>

          <section className="rounded-2xl border border-border bg-card p-5 space-y-2 text-xs">
            <h2 className="flex items-center gap-1.5 font-semibold"><Mail className="h-4 w-4 text-primary" /> Employer Correspondence</h2>
            {detail.responses.map((r) => (
              <div key={r.classification_id} className="rounded-lg border border-border bg-background p-2.5">
                <div className="font-medium">{r.subject}</div>
                <div className="text-muted-foreground">{r.category} · {Math.round(r.confidence * 100)}%</div>
              </div>
            ))}
            {detail.responses.length === 0 && (
              <p className="text-muted-foreground">No linked employer responses yet.</p>
            )}
          </section>
        </div>

        <div className="space-y-4">
          <section className="rounded-2xl border border-border bg-card p-5 space-y-3 text-xs">
            <h2 className="flex items-center gap-1.5 font-semibold"><FileText className="h-4 w-4 text-primary" /> Candidate Notes</h2>
            <form onSubmit={handleAddNote} className="flex gap-2">
              <input
                value={noteText}
                onChange={(e) => setNoteText(e.target.value)}
                placeholder="Add preparation or follow-up note..."
                className="flex-1 rounded-lg border border-border bg-background px-3 py-1.5"
              />
              <Button size="sm" type="submit">Add</Button>
            </form>
            <div className="space-y-2">
              {detail.notes.map((n) => (
                <div key={n.id} className="rounded-lg border border-border bg-background p-2.5">
                  <div>{n.content}</div>
                  <div className="mt-1 text-[10px] text-muted-foreground">{new Date(n.created_at).toLocaleString()}</div>
                </div>
              ))}
            </div>
          </section>

          <section className="rounded-2xl border border-border bg-card p-5 space-y-2 text-xs">
            <h2 className="font-semibold">Activity Timeline</h2>
            {detail.timeline.map((t) => (
              <div key={t.id} className="border-l-2 border-primary/40 pl-3 py-1">
                <div className="font-medium">{t.title} <span className="text-muted-foreground">({t.actor_type})</span></div>
                <div className="text-muted-foreground">{t.detail}</div>
              </div>
            ))}
          </section>
        </div>
      </div>
    </div>
  );
}
