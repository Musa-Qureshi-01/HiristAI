"use client";

import { useAuth } from "@clerk/nextjs";
import { AlertCircle, CheckCircle2, Link2, Unlink } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { applicationsListUrl } from "@/features/applications/api/client";
import {
  correctResponseUrl,
  linkResponseUrl,
  responsesListUrl,
  unlinkResponseUrl,
} from "../api/client";

type ResponseItem = {
  id: string;
  message_id: string;
  subject: string;
  sender_email: string;
  received_at: string;
  category: string;
  classification_source: string;
  employer_name: string;
  requisition_id: string;
  confirmation_id: string;
  meeting_url: string;
  requested_action: string;
  evidence_refs: string[];
  confidence: number;
  needs_review: boolean;
  linked_application_id: string | null;
  linked_application_title: string | null;
};

type AppOption = { id: string; job_title: string; company_name: string };

export function ResponsesWorkspace() {
  const { getToken } = useAuth();
  const [items, setItems] = useState<ResponseItem[]>([]);
  const [apps, setApps] = useState<AppOption[]>([]);
  const [filterReview, setFilterReview] = useState<"all" | "review">("all");
  const [selectedApp, setSelectedApp] = useState<Record<string, string>>({});
  const [statusMsg, setStatusMsg] = useState("");

  const authFetch = useCallback(
    async (url: string, init?: RequestInit) => {
      const token = await getToken();
      return fetch(url, {
        ...init,
        headers: {
          "Content-Type": "application/json",
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
          ...(init?.headers ?? {}),
        },
      });
    },
    [getToken],
  );

  const loadAll = useCallback(async () => {
    const [rRes, aRes] = await Promise.all([
      authFetch(responsesListUrl(filterReview === "review" ? true : undefined)),
      authFetch(applicationsListUrl()),
    ]);
    if (rRes.ok) {
      const data = await rRes.json();
      setItems(data.items ?? []);
    }
    if (aRes.ok) {
      setApps(await aRes.json());
    }
  }, [authFetch, filterReview]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  async function handleConfirmCategory(id: string, category: string) {
    const res = await authFetch(correctResponseUrl(id), {
      method: "POST",
      body: JSON.stringify({ category, mark_reviewed: true }),
    });
    if (res.ok) {
      setStatusMsg("Classification confirmed.");
      await loadAll();
    }
  }

  async function handleLink(id: string) {
    const appId = selectedApp[id];
    if (!appId) return;
    const res = await authFetch(linkResponseUrl(id), {
      method: "POST",
      body: JSON.stringify({ application_id: appId }),
    });
    if (res.ok) {
      setStatusMsg("Linked response to application.");
      await loadAll();
    }
  }

  async function handleUnlink(id: string) {
    const res = await authFetch(unlinkResponseUrl(id), { method: "POST" });
    if (res.ok) {
      setStatusMsg("Unlinked response and moved to review queue.");
      await loadAll();
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-border pb-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-primary">
            TASK-09A · Response Intelligence
          </p>
          <h1 className="mt-1 font-display text-3xl text-foreground">
            Classified Employer Responses &amp; Review Queue
          </h1>
        </div>
        <div className="flex gap-2">
          <Button
            size="sm"
            variant={filterReview === "all" ? "default" : "outline"}
            onClick={() => setFilterReview("all")}
          >
            All Responses
          </Button>
          <Button
            size="sm"
            variant={filterReview === "review" ? "default" : "outline"}
            onClick={() => setFilterReview("review")}
          >
            Needs Review
          </Button>
        </div>
      </div>

      {statusMsg && (
        <div className="rounded-xl border border-primary/30 bg-primary/5 px-4 py-2.5 text-xs">
          {statusMsg}
        </div>
      )}

      <div className="space-y-4">
        {items.length === 0 ? (
          <div className="rounded-2xl border border-border bg-card p-8 text-center text-sm text-muted-foreground">
            No classified employer responses yet.
          </div>
        ) : (
          items.map((item) => (
            <div key={item.id} className="rounded-2xl border border-border bg-card p-5 space-y-3">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="rounded-full bg-primary/10 px-2.5 py-0.5 text-xs font-semibold text-primary">
                      {item.category}
                    </span>
                    <span className="text-xs text-muted-foreground">
                      {Math.round(item.confidence * 100)}% confidence · {item.classification_source}
                    </span>
                  </div>
                  <h2 className="mt-1 font-medium text-foreground">{item.subject}</h2>
                  <p className="text-xs text-muted-foreground">
                    {item.employer_name || item.sender_email} · {new Date(item.received_at).toLocaleString()}
                  </p>
                </div>
                {item.needs_review ? (
                  <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/10 px-2.5 py-0.5 text-xs font-medium text-amber-700">
                    <AlertCircle className="h-3.5 w-3.5" /> Needs Review
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/10 px-2.5 py-0.5 text-xs font-medium text-emerald-700">
                    <CheckCircle2 className="h-3.5 w-3.5" /> Verified
                  </span>
                )}
              </div>

              {item.requested_action && (
                <p className="text-xs text-foreground">
                  <strong>Requested Action:</strong> {item.requested_action}
                </p>
              )}

              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-3 text-xs">
                <div className="flex flex-wrap items-center gap-2">
                  {item.linked_application_id ? (
                    <>
                      <span className="rounded bg-secondary px-2 py-1 font-medium">
                        Linked: {item.linked_application_title ?? item.linked_application_id}
                      </span>
                      <Button size="sm" variant="outline" onClick={() => void handleUnlink(item.id)}>
                        <Unlink className="mr-1 h-3 w-3" /> Unlink
                      </Button>
                    </>
                  ) : (
                    <>
                      <select
                        aria-label="Link to application"
                        value={selectedApp[item.id] ?? ""}
                        onChange={(e) => setSelectedApp((p) => ({ ...p, [item.id]: e.target.value }))}
                        className="rounded border border-border bg-background px-2 py-1 text-xs"
                      >
                        <option value="">Select application to link...</option>
                        {apps.map((a) => (
                          <option key={a.id} value={a.id}>
                            {a.job_title} @ {a.company_name}
                          </option>
                        ))}
                      </select>
                      <Button size="sm" variant="outline" onClick={() => void handleLink(item.id)}>
                        <Link2 className="mr-1 h-3 w-3" /> Link Application
                      </Button>
                    </>
                  )}
                </div>

                {item.needs_review && (
                  <Button size="sm" onClick={() => void handleConfirmCategory(item.id, item.category)}>
                    Confirm Classification
                  </Button>
                )}
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}

