"use client";

import { useAuth } from "@clerk/nextjs";
import { CheckCircle2, Mail, RefreshCw, ShieldCheck, Unplug } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  integrationConnectUrl,
  integrationDisconnectUrl,
  integrationsOverviewUrl,
  integrationSyncUrl,
} from "../api/client";

type CatalogItem = {
  provider: string;
  display_name: string;
  category: string;
  enabled: boolean;
  status_label: string;
};

type Connection = {
  id: string;
  provider: string;
  account_email: string;
  scopes: string[];
  status: string;
  health_status: string;
  last_synced_at: string | null;
  last_error: string | null;
};

export function IntegrationsWorkspace() {
  const { getToken } = useAuth();
  const [catalog, setCatalog] = useState<CatalogItem[]>([]);
  const [connections, setConnections] = useState<Connection[]>([]);
  const [mcpTools, setMcpTools] = useState<string[]>([]);
  const [busy, setBusy] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string>("");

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

  const loadOverview = useCallback(async () => {
    const res = await authFetch(integrationsOverviewUrl());
    if (res.ok) {
      const data = await res.json();
      setCatalog(data.catalog ?? []);
      setConnections(data.connections ?? []);
      setMcpTools(data.mcp_status?.tools ?? []);
    }
  }, [authFetch]);

  useEffect(() => {
    void loadOverview();
  }, [loadOverview]);

  async function handleConnect(provider: string) {
    setBusy(provider);
    setStatusMsg("");
    const shortProvider = provider === "google_gmail" ? "google" : "microsoft";
    const res = await authFetch(integrationConnectUrl(shortProvider), {
      method: "POST",
      body: JSON.stringify({}),
    });
    if (res.ok) {
      const data = await res.json();
      window.location.href = data.auth_url;
      return;
    }
    const err = await res.json().catch(() => ({}));
    setStatusMsg(err?.error?.message ?? "OAuth credentials are not configured yet.");
    setBusy(null);
  }

  async function handleSync(connectionId: string) {
    setBusy(`sync-${connectionId}`);
    const res = await authFetch(integrationSyncUrl(connectionId), { method: "POST" });
    if (res.ok) {
      const run = await res.json();
      setStatusMsg(
        `Sync ${run.status}: fetched ${run.messages_fetched}, ingested ${run.messages_ingested}, classified ${run.responses_classified}.`,
      );
      await loadOverview();
    } else {
      setStatusMsg("Synchronization failed.");
    }
    setBusy(null);
  }

  async function handleDisconnect(connectionId: string) {
    setBusy(`disc-${connectionId}`);
    const res = await authFetch(integrationDisconnectUrl(connectionId), { method: "DELETE" });
    if (res.ok) {
      setStatusMsg("Disconnected account and purged credentials.");
      await loadOverview();
    }
    setBusy(null);
  }

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-border pb-5">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-primary">
            TASK-09A · Integration Hub
          </p>
          <h1 className="mt-1 font-display text-3xl text-foreground">
            Connected Accounts &amp; Scopes
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Connect Gmail or Outlook read-only to detect employer responses with PKCE OAuth and encrypted credentials.
          </p>
        </div>
        <Button size="sm" variant="outline" onClick={() => void loadOverview()} disabled={busy !== null}>
          <RefreshCw className="mr-1.5 h-3.5 w-3.5" /> Refresh Health
        </Button>
      </div>

      {statusMsg && (
        <div className="rounded-xl border border-primary/30 bg-primary/5 px-4 py-3 text-sm text-foreground">
          {statusMsg}
        </div>
      )}

      <section className="grid gap-4 md:grid-cols-2">
        {catalog.map((item) => {
          const activeConn = connections.find((c) => c.provider === item.provider);
          return (
            <div key={item.provider} className="rounded-2xl border border-border bg-card p-5 space-y-3">
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-center gap-2.5">
                  <Mail className="h-5 w-5 text-primary" />
                  <div>
                    <h2 className="font-medium text-foreground">{item.display_name}</h2>
                    <p className="text-xs text-muted-foreground capitalize">{item.category} provider</p>
                  </div>
                </div>
                {!item.enabled ? (
                  <span className="rounded-full bg-secondary px-2.5 py-0.5 text-[11px] font-medium text-muted-foreground">
                    Upcoming (TASK-09B)
                  </span>
                ) : activeConn ? (
                  <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/10 px-2.5 py-0.5 text-[11px] font-medium text-emerald-700">
                    <CheckCircle2 className="h-3 w-3" /> {activeConn.health_status}
                  </span>
                ) : (
                  <span className="rounded-full bg-secondary px-2.5 py-0.5 text-[11px] font-medium text-muted-foreground">
                    Not connected
                  </span>
                )}
              </div>

              {activeConn && (
                <div className="rounded-xl border border-border bg-background/60 p-3 text-xs space-y-1">
                  <div className="font-medium text-foreground">{activeConn.account_email}</div>
                  <div className="text-muted-foreground">
                    Scopes: {activeConn.scopes.join(", ") || "read-only"}
                  </div>
                  <div className="text-muted-foreground">
                    Last sync: {activeConn.last_synced_at ? new Date(activeConn.last_synced_at).toLocaleString() : "Never"}
                  </div>
                </div>
              )}

              <div className="flex flex-wrap gap-2 pt-1">
                {!item.enabled ? (
                  <Button size="sm" variant="outline" disabled>
                    Calendar Sync Upcoming
                  </Button>
                ) : activeConn ? (
                  <>
                    <Button
                      size="sm"
                      onClick={() => void handleSync(activeConn.id)}
                      disabled={busy !== null}
                    >
                      <RefreshCw className="mr-1.5 h-3.5 w-3.5" /> Sync Now
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => void handleDisconnect(activeConn.id)}
                      disabled={busy !== null}
                    >
                      <Unplug className="mr-1.5 h-3.5 w-3.5" /> Disconnect
                    </Button>
                  </>
                ) : (
                  <Button
                    size="sm"
                    onClick={() => void handleConnect(item.provider)}
                    disabled={busy !== null}
                  >
                    Connect {item.display_name.split(" ")[0]}
                  </Button>
                )}
              </div>
            </div>
          );
        })}
      </section>

      <section className="rounded-2xl border border-border bg-card p-5 space-y-2">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-primary" />
          <h3 className="text-sm font-semibold text-foreground">Internal Recruitment MCP Tool Registry</h3>
        </div>
        <p className="text-xs text-muted-foreground">
          Scoped to tenant-authorized recruitment data only (zero raw OAuth tokens, no mailbox delete/send tools).
        </p>
        <div className="flex flex-wrap gap-2 pt-1">
          {mcpTools.map((t) => (
            <code key={t} className="rounded bg-secondary px-2 py-1 text-xs text-foreground">
              {t}
            </code>
          ))}
        </div>
      </section>
    </div>
  );
}

