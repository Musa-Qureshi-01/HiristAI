"use client";

import { useAuth } from "@clerk/nextjs";
import { Bell, Check } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import {
  notificationReadUrl,
  notificationsListUrl,
  notificationsStreamUrl,
  notificationsUnreadCountUrl,
} from "../api/client";

type MiniNotification = {
  id: string;
  category: string;
  title: string;
  message: string;
  action_url: string;
  read_at: string | null;
  created_at: string;
};

export function NotificationBell() {
  const { getToken } = useAuth();
  const [unreadCount, setUnreadCount] = useState(0);
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<MiniNotification[]>([]);

  const loadUnread = useCallback(async () => {
    try {
      const token = await getToken();
      if (!token) return;
      const res = await fetch(notificationsUnreadCountUrl(), {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.ok) {
        const data = await res.json();
        setUnreadCount(Number(data.unread_count ?? 0));
      }
    } catch {
      // Non-blocking header indicator
    }
  }, [getToken]);

  const loadRecent = useCallback(async () => {
    try {
      const token = await getToken();
      if (!token) return;
      const res = await fetch(notificationsListUrl({ unread_only: false }), {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.ok) {
        const data = await res.json();
        setItems((data.items ?? []).slice(0, 6));
        setUnreadCount(Number(data.unread_count ?? 0));
      }
    } catch {
      // ignore
    }
  }, [getToken]);

  useEffect(() => {
    void loadUnread();
    const timer = setInterval(() => void loadUnread(), 25_000);
    const controller = new AbortController();

    async function connectSse() {
      try {
        const token = await getToken();
        if (!token) return;
        const resp = await fetch(notificationsStreamUrl(), {
          headers: { Authorization: `Bearer ${token}` },
          signal: controller.signal,
        });
        if (!resp.ok || !resp.body) return;
        const reader = resp.body.getReader();
        const decoder = new TextDecoder();
        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          const chunk = decoder.decode(value, { stream: true });
          const match = chunk.match(/data:\s*(\{.*\})/);
          if (match?.[1]) {
            const parsed = JSON.parse(match[1]);
            if (typeof parsed.unread_count === "number") {
              setUnreadCount(parsed.unread_count);
            }
          }
        }
      } catch {
        // Polling fallback remains active
      }
    }

    void connectSse();
    return () => {
      clearInterval(timer);
      controller.abort();
    };
  }, [getToken, loadUnread]);

  async function markOneRead(id: string) {
    const token = await getToken();
    if (!token) return;
    const res = await fetch(notificationReadUrl(id), {
      method: "PATCH",
      headers: { Authorization: `Bearer ${token}` },
    });
    if (res.ok) {
      setItems((prev) => prev.map((i) => (i.id === id ? { ...i, read_at: new Date().toISOString() } : i)));
      setUnreadCount((c) => Math.max(0, c - 1));
    }
  }

  return (
    <div className="relative">
      <button
        type="button"
        aria-label="Notifications"
        aria-expanded={open}
        onClick={() => {
          const next = !open;
          setOpen(next);
          if (next) void loadRecent();
        }}
        className="relative inline-flex items-center justify-center rounded-full border border-border bg-card p-2 text-foreground hover:bg-secondary"
      >
        <Bell className="h-4 w-4" />
        {unreadCount > 0 && (
          <span className="absolute -right-1 -top-1 inline-flex min-w-[18px] items-center justify-center rounded-full bg-primary px-1 text-[10px] font-semibold text-primary-foreground">
            {unreadCount > 99 ? "99+" : unreadCount}
          </span>
        )}
      </button>

      {open && (
        <div className="absolute right-0 z-50 mt-2 w-80 rounded-2xl border border-border bg-card p-3 shadow-lg">
          <div className="flex items-center justify-between border-b border-border pb-2">
            <span className="text-xs font-semibold text-foreground">Notifications</span>
            <Link
              href="/notifications"
              onClick={() => setOpen(false)}
              className="text-xs font-medium text-primary hover:underline"
            >
              View all
            </Link>
          </div>
          {items.length === 0 ? (
            <p className="py-6 text-center text-xs text-muted-foreground">No notifications yet.</p>
          ) : (
            <ul className="mt-2 max-h-72 space-y-1.5 overflow-y-auto">
              {items.map((n) => (
                <li
                  key={n.id}
                  className={`rounded-xl border px-3 py-2 text-xs ${
                    n.read_at ? "border-border/60 bg-background/50" : "border-primary/30 bg-primary/5"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <Link
                      href={n.action_url || "/notifications"}
                      onClick={() => setOpen(false)}
                      className="font-medium text-foreground hover:underline"
                    >
                      {n.title}
                    </Link>
                    {!n.read_at && (
                      <button
                        type="button"
                        aria-label="Mark notification as read"
                        onClick={() => void markOneRead(n.id)}
                        className="shrink-0 rounded p-0.5 text-muted-foreground hover:text-foreground"
                      >
                        <Check className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>
                  <p className="mt-0.5 line-clamp-2 text-[11px] text-muted-foreground">{n.message}</p>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
