"use client";

import {useSearchParams} from "next/navigation";
import {changeQuery} from "@/lib/use-workspace-state";
import {routes} from "@/config/workspaces";
import {useRef} from "react";
import {useWorkspaceApi} from "@/lib/use-workspace-api";
import {RequestNotice} from "@/components/request-notice";
import {
  Archive,
  Bell,
  Check,
  CheckCheck,
  ExternalLink,
  MailOpen,
  Search,
  Settings,
} from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  notificationArchiveUrl,
  notificationReadUrl,
  notificationsListUrl,
  notificationsReadAllUrl,
  notificationUnreadUrl,
} from "../api/client";

type NotificationItem = {
  id: string;
  category: string;
  priority: string;
  title: string;
  message: string;
  entity_type: string;
  entity_id: string;
  action_url: string;
  event_source: string;
  read_at: string | null;
  archived_at: string | null;
  created_at: string;
};

const CATEGORIES = [
  "",
  "JOB_ALERT",
  "RECOMMENDATION",
  "APPLICATION",
  "EMPLOYER_RESPONSE",
  "INTERVIEW",
  "ASSESSMENT",
  "FOLLOW_UP",
  "DOCUMENT",
  "INTEGRATION",
  "ACCOUNT",
  "SECURITY",
] as const;

export function NotificationsWorkspace() {
  const {authFetch,problem,setProblem}=useWorkspaceApi();
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const params=useSearchParams();const latest=useRef(0);
 const tab=params.get("view")==="unread"?"unread":"all",category=params.get("category")??"",query=params.get("q")??"";
 const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);



  const load = useCallback(async () => {
    const key=++latest.current;setLoading(true);setProblem('');
    setError(null);
    try {
      const res = await authFetch(
        notificationsListUrl({
          unread_only: tab === "unread",
          category: category || undefined,
          q: query.trim() || undefined,
        }),
      );
      if (!res.ok) throw new Error(`Failed to load notifications (${res.status}).`);
      const data = await res.json();
      if(key!==latest.current)return;setItems(data.items ?? []);
      setUnreadCount(Number(data.unread_count ?? 0));
    } catch (err) {
      if(key===latest.current)setError(err instanceof Error ? err.message : "Unable to load notifications.");
    } finally {
      if(key===latest.current)setLoading(false);
    }
  }, [authFetch, tab, category, query,setProblem]);

  useEffect(() => {
    const timer=setTimeout(()=>void load(),300);return ()=>clearTimeout(timer);
  }, [load]);

  async function handleReadAll() {
    const res = await authFetch(notificationsReadAllUrl(), { method: "POST" });
    if(res.ok){window.dispatchEvent(new Event("notifications-changed"));await load()}else setError("Could not update notifications. Try again.");
  }

  async function toggleRead(item: NotificationItem) {
    const url = item.read_at ? notificationUnreadUrl(item.id) : notificationReadUrl(item.id);
    const res = await authFetch(url, { method: "PATCH" });
    if(res.ok){window.dispatchEvent(new Event("notifications-changed"));await load()}else setError("Could not update notifications. Try again.");
  }

  async function handleArchive(id: string) {
    const res = await authFetch(notificationArchiveUrl(id), { method: "POST" });
    if(res.ok){window.dispatchEvent(new Event("notifications-changed"));await load()}else setError("Could not update notifications. Try again.");
  }

  return (
    <div className="space-y-6">
<RequestNotice message={problem} dismiss={()=>setProblem("")}/>
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-border pb-5">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-primary">
            Notification Center
          </p>
          <h1 className="mt-1 font-display text-3xl text-foreground">
            Career updates
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            {loading?"Checking for updates…":error?"Updates unavailable":unreadCount+" unread "+(unreadCount===1?"notification":"notifications")+" across your applications, interviews, and alerts."}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button size="sm" variant="outline" asChild>
            <Link href={routes.preferences}>
              <Settings className="mr-1.5 h-3.5 w-3.5" /> Preferences
            </Link>
          </Button>
          <Button size="sm" variant="outline" onClick={() => void handleReadAll()} disabled={loading||!!error||unreadCount === 0}>
            <CheckCheck className="mr-1.5 h-3.5 w-3.5" /> Mark all read
          </Button>
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Button size="sm" variant={tab === "all" ? "default" : "outline"} onClick={() => changeQuery({view:"all"})}>
            All
          </Button>
          <Button size="sm" variant={tab === "unread" ? "default" : "outline"} onClick={() => changeQuery({view:"unread"})}>
            Unread {!loading&&!error&&"("+unreadCount+")"}
          </Button>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Filter by category"
            value={category}
            onChange={(e) => changeQuery({category:e.target.value})}
            className="rounded-lg border border-border bg-card px-3 py-1.5 text-sm text-foreground"
          >
            {CATEGORIES.map((c) => (
              <option key={c || "all"} value={c}>
                {c ? c.replaceAll("_", " ") : "All categories"}
              </option>
            ))}
          </select>
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted-foreground" />
            <input
              value={query}
              onChange={(e) => changeQuery({q:e.target.value},true)}
              aria-label="Search notifications" placeholder="Search updates..."
              className="rounded-lg border border-border bg-card py-1.5 pl-8 pr-3 text-sm text-foreground"
            />
          </div>
        </div>
      </div>

      {error && (
        <div className="flex items-center justify-between rounded-xl border border-rose-300 bg-rose-50 px-4 py-3 text-sm text-rose-900">
          <span>{!problem&&error}</span>
          <Button size="sm" variant="outline" onClick={() => void load()}>
            Retry
          </Button>
        </div>
      )}

      {error?null:loading ? (
        <div className="space-y-2">
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-20 animate-pulse rounded-xl border border-border bg-card/60" />
          ))}
        </div>
      ) : items.length === 0 ? (
        <div className="rounded-2xl border border-border bg-card p-10 text-center">
          <Bell className="mx-auto h-8 w-8 text-muted-foreground" />
          <h2 className="mt-3 text-base font-semibold text-foreground">{query||category?"No matching notifications":"You are all caught up"}</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            New job alert matches, interview reminders, and application updates will appear here.
          </p>
        </div>
      ) : (
        <ul className="divide-y divide-border overflow-hidden rounded-2xl border border-border bg-card">
          {items.map((item) => (
            <li
              key={item.id}
              className={`flex flex-wrap items-start justify-between gap-4 px-5 py-4 ${
                item.read_at ? "bg-card" : "bg-primary/5"
              }`}
            >
              <div className="min-w-0 flex-1 space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="rounded-full bg-secondary px-2 py-0.5 text-[11px] font-medium text-foreground">
                    {item.category.replaceAll("_", " ")}
                  </span>
                  {item.priority === "urgent" || item.priority === "high" ? (
                    <span className="rounded-full bg-amber-500/15 px-2 py-0.5 text-[11px] font-medium text-amber-900">
                      {item.priority}
                    </span>
                  ) : null}
                  <span className="text-xs text-muted-foreground">
                    {new Date(item.created_at).toLocaleString()}
                  </span>
                </div>
                <p className="font-medium text-foreground">{item.title}</p>
                <p className="text-sm text-muted-foreground">{item.message}</p>
                {item.action_url && (
                  <Link
                    href={item.action_url}
                    className="inline-flex items-center gap-1 pt-1 text-xs font-medium text-primary hover:underline"
                  >
                    Open details <ExternalLink className="h-3 w-3" />
                  </Link>
                )}
              </div>

              <div className="flex items-center gap-1.5">
                <Button size="sm" variant="ghost" onClick={() => void toggleRead(item)}>
                  {item.read_at ? (
                    <>
                      <MailOpen className="mr-1 h-3.5 w-3.5" /> Unread
                    </>
                  ) : (
                    <>
                      <Check className="mr-1 h-3.5 w-3.5" /> Read
                    </>
                  )}
                </Button>
                <Button size="sm" variant="ghost" onClick={() => void handleArchive(item.id)}>
                  <Archive className="mr-1 h-3.5 w-3.5" /> Archive
                </Button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
