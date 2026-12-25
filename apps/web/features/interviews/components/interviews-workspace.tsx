"use client";

import Link from "next/link";
import {routes,trackerLink} from "@/config/workspaces";
import {useSearchParams} from "next/navigation";
import {useWorkspaceApi} from "@/lib/use-workspace-api";
import {RequestNotice} from "@/components/request-notice";
import { Calendar, CheckCircle2, ClipboardList, ExternalLink } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { trackerListUrl } from "@/features/application-tracker/api/client";
import {
  assessmentPatchUrl,
  assessmentsListUrl,
  interviewPatchUrl,
  interviewsListUrl,
} from "../api/client";

type Interview = {
  id: string;
  tracking_id: string;
  company_name: string;
  job_title: string;
  round_number: number;
  title: string;
  starts_at: string;
  ends_at: string;
  original_timezone: string;
  status: string;
  meeting_url: string;
  prep_notes: string;
  needs_confirmation: boolean;
};

type Assessment = {
  id: string;
  tracking_id: string;
  company_name: string;
  job_title: string;
  title: string;
  deadline_at: string | null;
  status: string;
  assessment_url: string;
};

type AppOpt = { id: string; company_name: string; job_title: string };

export function InterviewsWorkspace() {
  const {authFetch,problem,setProblem}=useWorkspaceApi();
  const [tab, setTab] = useState<"interviews" | "assessments">("interviews");
  const [interviews, setInterviews] = useState<Interview[]>([]);
  const [assessments, setAssessments] = useState<Assessment[]>([]);
  const [apps, setApps] = useState<AppOpt[]>([]);
  const params=useSearchParams(); const [trackingId,setTrackingId]=useState(params.get("tracking")??"");
  const [title, setTitle] = useState("");
  const [startsAt, setStartsAt] = useState("");
  const [endsAt, setEndsAt] = useState("");
  const [meetingUrl, setMeetingUrl] = useState("");



  const loadAll = useCallback(async () => {
    const [ivRes, assRes, appRes] = await Promise.all([
      authFetch(interviewsListUrl()),
      authFetch(assessmentsListUrl()),
      authFetch(trackerListUrl()),
    ]);
    if (ivRes.ok) setInterviews(await ivRes.json());
    if (assRes.ok) setAssessments(await assRes.json());
    if (appRes.ok) {
      const data = await appRes.json();
      setApps(data.items ?? []);
    }
  }, [authFetch]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  async function handleCreateInterview(e: React.FormEvent) {
    e.preventDefault();
    if(!apps.some(a=>a.id===trackingId)||!startsAt||!endsAt)return;if(endsAt<=startsAt){setProblem("End time must be after start time.");return}setProblem("")
    const res = await authFetch(interviewsListUrl(), {
      method: "POST",
      body: JSON.stringify({
        tracking_id: trackingId,
        title: title || "Technical Interview",
        starts_at: new Date(startsAt).toISOString(),
        ends_at: new Date(endsAt).toISOString(),
        original_timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC",
        meeting_url: meetingUrl,
      }),
    });
    if (res.ok) {
      setTitle("");
      setMeetingUrl("");setStartsAt("");setEndsAt("");
      await loadAll();
    }
  }

  async function updateInterviewStatus(id: string, status: string) {
    await authFetch(interviewPatchUrl(id), {
      method: "PATCH",
      body: JSON.stringify({ status, needs_confirmation: false }),
    });
    await loadAll();
  }

  async function updateAssessmentStatus(id: string, status: string) {
    await authFetch(assessmentPatchUrl(id), {
      method: "PATCH",
      body: JSON.stringify({ status }),
    });
    await loadAll();
  }

  return (
    <div className="space-y-6">
<RequestNotice message={problem} dismiss={()=>setProblem("")}/>
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-border pb-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-primary">
            Interviews &amp; Assessments
          </p>
          <h1 className="mt-1 font-display text-3xl text-foreground">
            Interview Rounds &amp; Deadlines
          </h1>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant={tab === "interviews" ? "default" : "outline"} onClick={() => setTab("interviews")}>
            <Calendar className="mr-1.5 h-3.5 w-3.5" /> Interviews ({interviews.length})
          </Button>
          <Button size="sm" variant={tab === "assessments" ? "default" : "outline"} onClick={() => setTab("assessments")}>
            <ClipboardList className="mr-1.5 h-3.5 w-3.5" /> Assessments ({assessments.length})
          </Button>
        </div>
      </div>

      <div className="flex flex-wrap gap-4 text-sm"><Link className="underline" href={routes.calendar}>View calendar</Link><Link className="underline" href={routes.tracker}>Manage tracked roles</Link><span>Times in {Intl.DateTimeFormat().resolvedOptions().timeZone}</span></div>{tab === "interviews" ? (
        <div className="space-y-5">
          <form onSubmit={handleCreateInterview} className="grid gap-3 rounded-2xl border border-border bg-card p-5 text-xs items-end sm:grid-cols-2 xl:grid-cols-3">
            <label className="grid gap-2">Tracked role<select required
              value={trackingId}
              onChange={(e) => setTrackingId(e.target.value)}
              className="rounded-lg border border-border bg-background px-2.5 py-2"
            >
              <option value="">Select tracked role...</option>
              {apps.map((a) => (
                <option key={a.id} value={a.id}>{a.company_name} — {a.job_title}</option>
              ))}
            </select></label>
            <label className="grid gap-2">Title<input
              required
              placeholder="Interview title *"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="rounded-lg border border-border bg-background px-2.5 py-2"
            /></label>
            <label className="grid gap-2">Start<input
              required
              type="datetime-local"
              value={startsAt}
              onChange={(e) => setStartsAt(e.target.value)}
              className="rounded-lg border border-border bg-background px-2.5 py-2"
            /></label>
            <label className="grid gap-2">End<input
              required
              type="datetime-local"
              value={endsAt}
              onChange={(e) => setEndsAt(e.target.value)}
              className="rounded-lg border border-border bg-background px-2.5 py-2"
            /></label>
            <label className="grid gap-2">Meeting URL (optional)<input className="ws-field" type="url" value={meetingUrl} onChange={e=>setMeetingUrl(e.target.value)}/></label><Button size="sm" type="submit" disabled={!apps.some(a=>a.id===trackingId)}>Schedule Round</Button>
          </form>

          <div className="space-y-3">
            {interviews.map((iv) => (
              <div key={iv.id} className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-border bg-card p-4 text-xs">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="rounded-full bg-primary/10 px-2 py-0.5 font-semibold text-primary">{iv.status}</span>
                    {iv.needs_confirmation && (
                      <span className="rounded-full bg-amber-500/15 px-2 py-0.5 text-amber-800">Needs confirmation</span>
                    )}
                  </div>
                  <div className="mt-1 font-medium text-foreground"><Link className="underline" href={trackerLink(iv.tracking_id)}>{iv.title} · {iv.company_name}</Link></div>
                  <div className="text-muted-foreground">
                    {new Date(iv.starts_at).toLocaleString()} (original zone {iv.original_timezone})
                  </div>
                </div>
                <div className="flex flex-wrap gap-2">
                  {iv.meeting_url && (
                    <a href={iv.meeting_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 rounded border border-border px-2.5 py-1 underline">
                      Join <ExternalLink className="h-3 w-3" />
                    </a>
                  )}
                  {iv.status === "PROPOSED" && (
                    <Button size="sm" onClick={() => void updateInterviewStatus(iv.id, "SCHEDULED")}>Confirm</Button>
                  )}
                  {iv.status === "SCHEDULED" && (
                    <Button size="sm" variant="outline" onClick={() => void updateInterviewStatus(iv.id, "COMPLETED")}>
                      <CheckCircle2 className="mr-1 h-3.5 w-3.5" /> Mark Completed
                    </Button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      ) : (
        <div className="space-y-3">
          {assessments.map((ass) => (
            <div key={ass.id} className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-border bg-card p-4 text-xs">
              <div>
                <span className="rounded-full bg-primary/10 px-2 py-0.5 font-semibold text-primary">{ass.status}</span>
                <div className="mt-1 font-medium text-foreground"><Link className="underline" href={trackerLink(ass.tracking_id)}>{ass.title} · {ass.company_name}</Link></div>
                <div className="text-muted-foreground">
                  Deadline: {ass.deadline_at ? new Date(ass.deadline_at).toLocaleString() : "Not specified"}
                </div>
              </div>
              <div className="flex gap-2">
                {ass.status !== "COMPLETED" && (
                  <Button size="sm" variant="outline" onClick={() => void updateAssessmentStatus(ass.id, "COMPLETED")}>
                    Mark Completed
                  </Button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
