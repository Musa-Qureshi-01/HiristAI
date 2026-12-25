"use client";

import {routes,trackerLink} from "@/config/workspaces";import {useSearchParams} from "next/navigation";import {changeQuery,useUnsavedChanges} from "@/lib/use-workspace-state";import {useRef} from "react";
import {useWorkspaceApi} from "@/lib/use-workspace-api";
import {RequestNotice} from "@/components/request-notice";
import { AlertTriangle, CheckCircle2, Clock, Copy, Sparkles, XCircle } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  followupCompleteUrl,
  followupCopyUrl,
  followupDismissUrl,
  followupDraftUrl,
  followupsListUrl,
  followupSnoozeUrl,
} from "../api/client";

type Draft = {
  id: string;
  subject: string;
  body_text: string;
  model_used: string;
  copied_at: string | null;
};

type FollowupItem = {
  id: string;
  tracking_id: string;
  company_name: string;
  job_title: string;
  applied_at: string;
  outcome_stage: string;
  status: string;
  due_at: string;
  reason: string;
  latest_draft: Draft | null;
  mailbox_sync_stale: boolean;
  sync_notice: string;
};

const BUCKETS = ["due", "overdue", "upcoming", "snoozed", "completed", "dismissed"] as const;

export function FollowupsWorkspace() {
  const {authFetch,problem,setProblem}=useWorkspaceApi();
  const params=useSearchParams();const bucket=BUCKETS.find(b=>b===params.get("bucket"))??"due";const tracking=params.get("tracking");
 const latest=useRef(0);const preferred=useRef("");const [dirty,setDirty]=useState(false);useUnsavedChanges(dirty);
  const [items, setItems] = useState<FollowupItem[]>([]);
  const [selected, setSelected] = useState<FollowupItem | null>(null);
  const [subject, setSubject] = useState("");
  const [bodyText, setBodyText] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);



  const load = useCallback(async () => {
    const key=++latest.current;setLoading(true);setProblem("");setSelected(null);setItems([]);
    try {
      const res = await authFetch(followupsListUrl(bucket));
      if (res.ok) {
        const data: FollowupItem[] = await res.json();
        if(key!==latest.current)return;
 const list=tracking?data.filter(f=>f.tracking_id===tracking):data;setItems(list);
 const target=list.find(f=>f.id===preferred.current)??list[0];
 if(target){setSelected(target);setSubject(target.latest_draft?.subject??"");setBodyText(target.latest_draft?.body_text??"")}
 setDirty(false);
 }} finally{if(key===latest.current)setLoading(false)}
 },[authFetch,bucket,tracking,setProblem]);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleGenerateDraft() {
    if (!selected) return;
    setBusy(true);
    setNotice(null);
    try {
      const res = await authFetch(followupDraftUrl(selected.id), {
        method: "POST",
        body: JSON.stringify({ tone: "professional" }),
      });
      if (res.ok) {
        const draft: Draft = await res.json();
        setSubject(draft.subject);
        setBodyText(draft.body_text);
        setNotice("Draft generated using verified application facts.");
        await load();
      }
    } finally {
      setBusy(false);
    }
  }

  async function handleSaveDraft() {
    if (!selected) return;
    setBusy(true);
    const res = await authFetch(followupDraftUrl(selected.id), {
      method: "PATCH",
      body: JSON.stringify({ subject, body_text: bodyText }),
    });
    if(res.ok){const saved=await res.json();setSelected({...selected,latest_draft:saved});setItems(list=>list.map(f=>f.id===selected.id?{...f,latest_draft:saved}:f));setDirty(false);setNotice("Draft edits saved.")}
    setBusy(false);
  }

  async function handleCopy() {
    if (!selected || !bodyText) return;
    try{await navigator.clipboard.writeText(`Subject: ${subject}\n\n${bodyText}`);
    }catch{setNotice("Clipboard unavailable. Select and copy the draft text manually.");return}if(selected.latest_draft&&!dirty)await authFetch(followupCopyUrl(selected.id), { method: "POST" });
    setNotice("Copied draft to clipboard (send manually from your email client — not auto-sent).");
  }

  async function handleAction(url: string, body?: object) {
    setBusy(true);
    const res=await authFetch(url, {
      method: "POST",
      body: body ? JSON.stringify(body) : undefined,
    });
    setBusy(false);
    if(res.ok)await load();
  }

  const staleNotice = items[0]?.mailbox_sync_stale ? items[0].sync_notice : "";

  return (
    <div className="space-y-6">
<RequestNotice message={problem} dismiss={()=>setProblem("")}/>
      <div className="border-b border-border pb-5">
        <p className="text-xs font-semibold uppercase tracking-[0.18em] text-primary">Follow-up Queue</p>
        <h1 className="mt-1 font-display text-3xl text-foreground">Application Follow-ups</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Review applications awaiting an update, draft grounded follow-up messages, and copy them to send manually.
        </p>
      </div>

      {staleNotice && (
        <div className="flex items-center gap-2 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-xs text-amber-900">
          <AlertTriangle className="h-4 w-4 shrink-0" />
          <span>{staleNotice} <Link href={routes.integrations} className="underline">Review integrations</Link></span>
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        {tracking&&<Button disabled={dirty||busy} variant="outline" onClick={()=>changeQuery({tracking:""})}>Show all roles</Button>}{BUCKETS.map((b) => (
          <Button key={b} size="sm" variant={bucket === b ? "default" : "outline"} aria-pressed={bucket===b} disabled={dirty||busy} onClick={()=>{setNotice(null);changeQuery({bucket:b})}}>
            {b.charAt(0).toUpperCase() + b.slice(1)}
          </Button>
        ))}
      </div>

      {notice && (
        <div className="rounded-xl border border-primary/30 bg-primary/5 px-4 py-3 text-sm text-foreground">
          {notice}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-2.5">
          {loading ? (
            <div className="h-32 animate-pulse rounded-2xl border border-border bg-card/60" />
          ) : items.length === 0 ? (
            <div className="rounded-2xl border border-border bg-card p-6 text-sm text-muted-foreground">
              {!problem&&<>No follow-ups in {bucket}.</>}
            </div>
          ) : (
            items.map((item) => (
              <button
                key={item.id} disabled={dirty||busy}
                type="button"
                onClick={() => {
                  preferred.current=item.id;setSelected(item);setNotice(null);
                  setSubject(item.latest_draft?.subject ?? "");
                  setBodyText(item.latest_draft?.body_text ?? "");
                }}
                className={`w-full rounded-2xl border p-4 text-left transition ${
                  selected?.id === item.id ? "border-primary bg-primary/5" : "border-border bg-card"
                }`}
              >
                <div className="font-medium text-foreground">{item.company_name}</div>
                <div className="text-xs text-muted-foreground">{item.job_title}</div>
                <div className="mt-2 flex items-center justify-between text-[11px] text-muted-foreground">
                  <span>{item.outcome_stage}</span>
                  <span>Due {new Date(item.due_at).toLocaleDateString()}</span>
                </div>
              </button>
            ))
          )}
        </div>

        <div className="rounded-2xl border border-border bg-card p-5 lg:col-span-2">
          {selected ? (
            <div className="space-y-4">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border pb-4">
                <div>
                  <h2 className="text-lg font-semibold text-foreground">
                    {selected.company_name} — {selected.job_title}
                  </h2>
                  <p className="text-xs text-muted-foreground">
                    Applied {new Date(selected.applied_at).toLocaleDateString()} · {selected.reason}
                  </p>
                  <Link
                    href={trackerLink(selected.tracking_id)}
                    className="mt-1 inline-block text-xs font-medium text-primary hover:underline"
                  >
                    Open application timeline
                  </Link>
                </div>

                <div className="flex flex-wrap gap-2">
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={busy||dirty}
                    onClick={() => void handleAction(followupSnoozeUrl(selected.id), { days: 3 })}
                  >
                    <Clock className="mr-1 h-3.5 w-3.5" /> Snooze 3d
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={busy||dirty}
                    onClick={() => void handleAction(followupDismissUrl(selected.id))}
                  >
                    <XCircle className="mr-1 h-3.5 w-3.5" /> Dismiss
                  </Button>
                  <Button
                    size="sm"
                    disabled={busy||dirty}
                    onClick={() => void handleAction(followupCompleteUrl(selected.id))}
                  >
                    <CheckCircle2 className="mr-1 h-3.5 w-3.5" /> Complete
                  </Button>
                </div>
              </div>

              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                    Follow-up draft {dirty&&<button type="button" disabled={busy} className="ml-2 underline" onClick={()=>{setSubject(selected.latest_draft?.subject??"");setBodyText(selected.latest_draft?.body_text??"");setDirty(false)}}>Discard edits</button>}
                  </span>
                  <Button size="sm" variant="outline" disabled={busy||dirty} onClick={() => void handleGenerateDraft()}>
                    <Sparkles className="mr-1.5 h-3.5 w-3.5" /> Generate Draft
                  </Button>
                </div>
                <input
                  value={subject}
                  onChange={(e) => {setDirty(true);setNotice(null);setSubject(e.target.value)}}
                  aria-label="Draft subject" disabled={busy} placeholder="Subject line..."
                  className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
                />
                <textarea
                  rows={7} aria-label="Draft body" disabled={busy}
                  value={bodyText}
                  onChange={(e) => {setDirty(true);setNotice(null);setBodyText(e.target.value)}}
                  placeholder="Generate or write a follow-up draft..."
                  className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
                />
                <div className="flex flex-wrap gap-2">
                  <Button size="sm" variant="outline" disabled={busy || !bodyText.trim()||!subject.trim()} onClick={() => void handleSaveDraft()}>
                    Save Draft
                  </Button>
                  <Button size="sm" disabled={busy || !bodyText} onClick={() => void handleCopy()}>
                    <Copy className="mr-1.5 h-3.5 w-3.5" /> Copy Draft
                  </Button>
                </div>
              </div>
            </div>
          ) : (
            <p className="text-sm text-muted-foreground">Select a follow-up item to view context and draft a message.</p>
          )}
        </div>
      </div>
    </div>
  );
}
