"use client";

import { useAuth } from "@clerk/nextjs";
import {
  AlertTriangle,
  Calendar,
  CheckCircle2,
  Loader2,
  RefreshCw,
  ShieldCheck,
  Unplug,
} from "lucide-react";
import {SettingsLinks} from "@/components/workspace";import {routes} from "@/config/workspaces";
import Link from "next/link";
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

type ProviderDefinition = {
  provider: string;
  displayName: string;
  category: "email" | "calendar";
  description: string;
  permissionsSummary: string;
  actionLabel: string;
};

const DEFAULT_PROVIDERS: ProviderDefinition[] = [
  {
    provider: "google_gmail",
    displayName: "Gmail",
    category: "email",
    description:
      "Automatically detect recruiter replies, interview invitations, assessment deadlines, and offer updates from your inbox.",
    permissionsSummary: "Read-only access to recruitment emails and metadata (no send or delete access).",
    actionLabel: "Connect Gmail",
  },
  {
    provider: "microsoft_outlook",
    displayName: "Microsoft Outlook",
    category: "email",
    description:
      "Track employer correspondence and application status updates across your Outlook or Microsoft 365 mailbox.",
    permissionsSummary: "Read-only access to mailbox messages and basic profile (no send or delete access).",
    actionLabel: "Connect Outlook",
  },
  {
    provider: "google_calendar",
    displayName: "Google Calendar",
    category: "calendar",
    description:
      "Sync confirmed interviews, prep blocks, and assessment deadlines with a dedicated HiristAI calendar.",
    permissionsSummary: "Create and update HiristAI-managed calendar events only.",
    actionLabel: "Connect Google Calendar",
  },
  {
    provider: "microsoft_calendar",
    displayName: "Outlook Calendar",
    category: "calendar",
    description:
      "Keep interviews and hiring milestones synchronized with your Outlook Calendar.",
    permissionsSummary: "Read and write events you approve for calendar synchronization.",
    actionLabel: "Connect Outlook Calendar",
  },
];

function ProviderLogo({ provider }: { provider: string }) {
  if (provider === "google_gmail") {
    return (
      <svg viewBox="0 0 24 24" className="h-6 w-6 shrink-0" aria-hidden="true">
        <path fill="#EA4335" d="M24 5.457v13.909c0 .904-.732 1.636-1.636 1.636h-3.819V11.73L12 16.64l-6.545-4.91v9.273H1.636A1.636 1.636 0 0 1 0 19.366V5.457c0-2.023 2.309-3.178 3.927-1.964L12 9.545l8.073-6.052C21.69 2.28 24 3.434 24 5.457Z" />
      </svg>
    );
  }
  if (provider === "microsoft_outlook" || provider === "microsoft_calendar") {
    return (
      <svg viewBox="0 0 24 24" className="h-6 w-6 shrink-0" aria-hidden="true">
        <path fill="#0078D4" d="M2 4.5 14 2v20L2 19.5V4.5Zm13.5-1H22v17h-6.5v-17Z" />
        <ellipse cx="8" cy="12" rx="3" ry="4" fill="#fff" />
      </svg>
    );
  }
  return (
    <svg viewBox="0 0 24 24" className="h-6 w-6 shrink-0" aria-hidden="true">
      <rect x="3" y="4" width="18" height="17" rx="2" fill="#fff" stroke="#4285F4" strokeWidth="2" />
      <path fill="#4285F4" d="M3 8h18v2H3z" />
      <text x="12" y="17" textAnchor="middle" fontSize="8" fontWeight="bold" fill="#1967D2">
        31
      </text>
    </svg>
  );
}

type UiState =
  | "not_connected"
  | "connecting"
  | "connected"
  | "synchronizing"
  | "reauth_required"
  | "failed"
  | "not_configured";

function resolveProviderState(
  provider: string,
  catalogItem: CatalogItem | undefined,
  conn: Connection | undefined,
  busy: string | null,
  unconfiguredProviders: Record<string, boolean>,
): { state: UiState; label: string; tone: string } {
  if (busy === `connect-${provider}`) {
    return {
      state: "connecting",
      label: "Connecting...",
      tone: "bg-amber-500/10 text-amber-800",
    };
  }
  if (conn && busy === `sync-${conn.id}`) {
    return {
      state: "synchronizing",
      label: "Synchronizing...",
      tone: "bg-blue-500/10 text-blue-800",
    };
  }
  if (unconfiguredProviders[provider] || (catalogItem && !catalogItem.enabled)) {
    return {
      state: "not_configured",
      label: "Provider not configured",
      tone: "bg-secondary text-muted-foreground",
    };
  }
  if (conn) {
    if (conn.health_status === "reauth_required" || conn.status === "reauth_required") {
      return {
        state: "reauth_required",
        label: "Reauthorization required",
        tone: "bg-amber-500/15 text-amber-900",
      };
    }
    if (conn.health_status === "error" || conn.health_status === "failed" || conn.status === "error") {
      return {
        state: "failed",
        label: "Connection failed",
        tone: "bg-rose-500/15 text-rose-900",
      };
    }
    return {
      state: "connected",
      label: "Connected",
      tone: "bg-emerald-500/10 text-emerald-700",
    };
  }
  return {
    state: "not_connected",
    label: "Not connected",
    tone: "bg-secondary text-muted-foreground",
  };
}

export function IntegrationsWorkspace() {
  const { getToken } = useAuth();
  const [catalog, setCatalog] = useState<CatalogItem[]>([]);
  const [connections, setConnections] = useState<Connection[]>([]);
  const [mcpTools, setMcpTools] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string>("");
  const [unconfiguredProviders, setUnconfiguredProviders] = useState<Record<string, boolean>>({});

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
    setLoading(true);
    setLoadError(null);
    try {
      const res = await authFetch(integrationsOverviewUrl());
      if (!res.ok) {
        const errBody = await res.json().catch(() => ({}));
        const msg = errBody?.error?.message || `Failed to load integrations (${res.status}).`;
        setLoadError(msg);
        return;
      }
      const data = await res.json();
      setCatalog(data.catalog ?? []);
      setConnections(data.connections ?? []);
      setMcpTools(data.mcp_status?.tools ?? []);
    } catch {
      setLoadError("Unable to reach the integration service. Please retry.");
    } finally {
      setLoading(false);
    }
  }, [authFetch]);

  useEffect(() => {
    void loadOverview();
  }, [loadOverview]);

  async function handleConnect(provider: string) {
    setBusy(`connect-${provider}`);
    setStatusMsg("");
    const shortProvider = provider;
    try {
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
      const msg = err?.error?.message ?? "Unable to start authorization flow.";
      if (res.status === 503 || msg.toLowerCase().includes("not configured")) {
        setUnconfiguredProviders((prev) => ({ ...prev, [provider]: true }));
      }
      setStatusMsg(msg);
    } catch {
      setStatusMsg("Network error while initiating authorization.");
    } finally {
      setBusy(null);
    }
  }

  async function handleSync(connectionId: string) {
    setBusy(`sync-${connectionId}`);
    setStatusMsg("");
    try {
      const res = await authFetch(integrationSyncUrl(connectionId), { method: "POST" });
      if (res.ok) {
        const run = await res.json();
        setStatusMsg(
          `Sync ${run.status}: fetched ${run.messages_fetched}, ingested ${run.messages_ingested}, classified ${run.responses_classified}.`,
        );
        await loadOverview();
      } else {
        const err = await res.json().catch(() => ({}));
        setStatusMsg(err?.error?.message ?? "Synchronization failed.");
      }
    } catch {
      setStatusMsg("Network error while synchronizing account.");
    } finally {
      setBusy(null);
    }
  }

  async function handleDisconnect(connectionId: string) {
    setBusy(`disc-${connectionId}`);
    setStatusMsg("");
    try {
      const res = await authFetch(integrationDisconnectUrl(connectionId), { method: "DELETE" });
      if (res.ok) {
        setStatusMsg("Disconnected account and removed stored credentials.");
        await loadOverview();
      } else {
        setStatusMsg("Failed to disconnect account.");
      }
    } finally {
      setBusy(null);
    }
  }

  const emailProviders = DEFAULT_PROVIDERS.filter((p) => p.category === "email");
  const calendarProviders = DEFAULT_PROVIDERS.filter((p) => p.category === "calendar");

  function renderProviderCard(def: ProviderDefinition) {
    const catalogItem = catalog.find((c) => c.provider === def.provider);
    const activeConn = connections.find((c) => c.provider === def.provider);
    const { state, label, tone } = resolveProviderState(
      def.provider,
      catalogItem,
      activeConn,
      busy,
      unconfiguredProviders,
    );

    return (
      <div
        key={def.provider}
        className="flex flex-col justify-between rounded-2xl border border-border bg-card p-5 space-y-4"
      >
        <div className="space-y-3">
          <div className="flex items-start justify-between gap-3">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-border bg-background">
                <ProviderLogo provider={def.provider} />
              </div>
              <div>
                <h3 className="font-medium text-foreground">{def.displayName}</h3>
                <p className="text-xs text-muted-foreground capitalize">{def.category} integration</p>
              </div>
            </div>
            <span
              className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-medium ${tone}`}
            >
              {state === "connected" && <CheckCircle2 className="h-3 w-3" />}
              {(state === "connecting" || state === "synchronizing") && (
                <Loader2 className="h-3 w-3 animate-spin" />
              )}
              {(state === "reauth_required" || state === "failed") && (
                <AlertTriangle className="h-3 w-3" />
              )}
              {label}
            </span>
          </div>

          <p className="text-xs leading-relaxed text-muted-foreground">{def.description}</p>

          <div className="rounded-xl border border-border/70 bg-background/50 p-3 text-xs text-muted-foreground">
            <span className="font-medium text-foreground">Permissions: </span>
            {def.permissionsSummary}
          </div>

          {activeConn && (
            <div className="rounded-xl border border-border bg-background/80 p-3 text-xs space-y-1">
              <div className="font-medium text-foreground">{activeConn.account_email}</div>
              <div className="text-muted-foreground">
                Granted scopes: {activeConn.scopes.join(", ") || "read-only"}
              </div>
              <div className="text-muted-foreground">
                Last synced:{" "}
                {activeConn.last_synced_at
                  ? new Date(activeConn.last_synced_at).toLocaleString()
                  : "Never"}
              </div>
              {activeConn.last_error && (
                <div className="text-rose-700">Error: {activeConn.last_error}</div>
              )}
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2 pt-1">
          {state === "not_configured" ? (
            <Button size="sm" variant="outline" disabled>
              Unavailable (Not Configured)
            </Button>
          ) : activeConn ? (
            <>
              {(state === "reauth_required" || state === "failed") && (
                <Button
                  size="sm"
                  onClick={() => void handleConnect(def.provider)}
                  disabled={busy !== null}
                >
                  Reconnect {def.displayName}
                </Button>
              )}
              <Button
                size="sm"
                variant={state === "connected" ? "default" : "outline"}
                onClick={() => void handleSync(activeConn.id)}
                disabled={busy !== null}
              >
                <RefreshCw className="mr-1.5 h-3.5 w-3.5" />
                {state === "synchronizing" ? "Synchronizing..." : "Sync Now"}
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
              onClick={() => void handleConnect(def.provider)}
              disabled={busy !== null}
            >
              {state === "connecting" ? "Redirecting..." : def.actionLabel}
            </Button>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-8"><SettingsLinks current="integrations"/>
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-border pb-5">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-primary">
            Integration Hub
          </p>
          <h1 className="mt-1 font-display text-3xl text-foreground">
            Connected Accounts &amp; Permissions
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Connect your email and calendar accounts to automatically detect interview invites,
            application updates, and schedule milestones.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button size="sm" variant="outline" asChild>
            <Link href={routes.calendar}>
              <Calendar className="mr-1.5 h-3.5 w-3.5" /> Career Calendar
            </Link>
          </Button>
          <Button size="sm" variant="outline" onClick={() => void loadOverview()} disabled={loading || busy !== null}>
            <RefreshCw className={`mr-1.5 h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh Status
          </Button>
        </div>
      </div>

      {loadError && (
        <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-300 bg-rose-50 px-4 py-3 text-sm text-rose-900">
          <div className="flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            <span>{loadError}</span>
          </div>
          <Button size="sm" variant="outline" onClick={() => void loadOverview()} disabled={loading}>
            Retry
          </Button>
        </div>
      )}

      {statusMsg && (
        <div className="rounded-xl border border-primary/30 bg-primary/5 px-4 py-3 text-sm text-foreground">
          {statusMsg}
        </div>
      )}

{loading?<p className="ws-panel text-sm" role="status">Checking provider connections…</p>:!loadError&&<><section className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold uppercase tracking-wider text-muted-foreground">
            Email Intelligence Providers
          </h2>

        </div>
        <div className="grid gap-4 md:grid-cols-2">{emailProviders.map(renderProviderCard)}</div>
      </section>

      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold uppercase tracking-wider text-muted-foreground">
            Calendar Synchronization
          </h2>
          <span className="text-xs text-muted-foreground">User-approved external sync</span>
        </div>
        <div className="grid gap-4 md:grid-cols-2">{calendarProviders.map(renderProviderCard)}</div>
      </section>

      <section className="rounded-2xl border border-border bg-card p-5 space-y-2">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-primary" />
          <h3 className="text-sm font-semibold text-foreground">Authorized Assistant Tools</h3>
        </div>
        <p className="text-xs text-muted-foreground">
          Read-only recruitment tools scoped to your account. No raw OAuth tokens or mailbox delete/send actions are exposed.
        </p>
        <div className="flex flex-wrap gap-2 pt-1">
          {mcpTools.map((t) => (
            <code key={t} className="rounded bg-secondary px-2 py-1 text-xs text-foreground">
              {t}
            </code>
          ))}
        </div>
</section></>}
</div>
);
}
