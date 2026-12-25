"use client";

import {SettingsLinks} from "@/components/workspace";import {useUnsavedChanges} from "@/lib/use-workspace-state";
import { useAuth } from "@clerk/nextjs";
import { Save } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { notificationPreferencesUrl } from "../api/client";

type Prefs = {
  timezone: string;
  quiet_hours_enabled: boolean;
  quiet_start_local: string;
  quiet_end_local: string;
  quiet_hours_policy: string;
  email_enabled: boolean;
  email_provider_configured: boolean;
  digest_frequency: string;
  category_settings: Record<string, { in_app?: boolean; email?: boolean }>;
  reminder_intervals: number[];
  default_followup_days: number;
};

const CONFIGURABLE_CATEGORIES = [
  "JOB_ALERT",
  "RECOMMENDATION",
  "APPLICATION",
  "EMPLOYER_RESPONSE",
  "INTERVIEW",
  "ASSESSMENT",
  "FOLLOW_UP",
  "DOCUMENT",
  "INTEGRATION",
] as const;

export function NotificationPreferencesWorkspace() {
  const { getToken } = useAuth();
  const [dirty,setDirty]=useState(false);useUnsavedChanges(dirty);const [prefs, setPrefs] = useState<Prefs | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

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

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await authFetch(notificationPreferencesUrl());
      if (!res.ok) throw new Error(`Failed to load preferences (${res.status})`);
      setPrefs(await res.json());setDirty(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load notification preferences.");
    } finally {
      setLoading(false);
    }
  }, [authFetch]);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    if (!prefs) return;
    setSaving(true);
    setNotice(null);
    setError(null);
    try {
      const res = await authFetch(notificationPreferencesUrl(), {
        method: "PATCH",
        body: JSON.stringify({
          timezone: prefs.timezone,
          quiet_hours_enabled: prefs.quiet_hours_enabled,
          quiet_start_local: prefs.quiet_start_local,
          quiet_end_local: prefs.quiet_end_local,
          quiet_hours_policy: prefs.quiet_hours_policy,
          email_enabled: prefs.email_enabled,
          digest_frequency: prefs.digest_frequency,
          category_settings: prefs.category_settings,
          reminder_intervals: prefs.reminder_intervals,
          default_followup_days: prefs.default_followup_days,
        }),
      });
      if (!res.ok) throw new Error(`Save failed (${res.status})`);
      setPrefs(await res.json());setDirty(false);
      setNotice("Notification preferences saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save preferences.");
    } finally {
      setSaving(false);
    }
  }

  function toggleCategory(cat: string, channel: "in_app" | "email") {
    if (!prefs) return;
    const cur = prefs.category_settings[cat] ?? { in_app: true, email: true };
    setPrefs({
      ...prefs,
      category_settings: {
        ...prefs.category_settings,
        [cat]: {
          ...cur,
          [channel]: !(cur[channel] ?? true),
        },
      },
    });
  }

  if (loading) {
    return <div className="h-48 animate-pulse rounded-2xl border border-border bg-card/60" />;
  }

  if (!prefs) {
    return (
      <div className="rounded-xl border border-rose-300 bg-rose-50 p-4 text-sm text-rose-900">
        {error || "Unable to load preferences."}{" "}
        <Button size="sm" variant="outline" onClick={() => void load()}>
          Retry
        </Button>
      </div>
    );
  }

  return (
    <form onChange={()=>{setDirty(true);setNotice(null)}} onSubmit={handleSave} className="space-y-6"><SettingsLinks current="preferences"/>
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-border pb-5">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-primary">Settings</p>
          <h1 className="mt-1 font-display text-3xl text-foreground">Notification Preferences</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Control delivery channels, digest cadence, quiet hours, and reminder lead times. Essential account and security notices always stay active.
          </p>
        </div>
        <Button type="submit" size="sm" disabled={saving}>
          <Save className="mr-1.5 h-3.5 w-3.5" /> {saving ? "Saving..." : "Save Preferences"}
        </Button>
      </div>

      {notice && (
        <div className="rounded-xl border border-emerald-300 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
          {notice}
        </div>
      )}
      {error && (
        <div className="rounded-xl border border-rose-300 bg-rose-50 px-4 py-3 text-sm text-rose-900">
          {error}
        </div>
      )}

      {!prefs.email_provider_configured && (
        <div className="rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-xs text-amber-900">
          External email delivery is running in local capture mode because an external sending key is not configured yet. In-app notifications and digests remain fully active.
        </div>
      )}

      <div className="grid gap-6 md:grid-cols-2">
        <section className="space-y-4 rounded-2xl border border-border bg-card p-5">
          <h2 className="text-sm font-semibold text-foreground">Delivery &amp; Digest</h2>
          <label className="flex items-center justify-between text-sm">
            <span>Enable email notifications</span>
            <input
              type="checkbox"
              checked={prefs.email_enabled}
              onChange={(e) => setPrefs({ ...prefs, email_enabled: e.target.checked })}
            />
          </label>
          <div>
            <label htmlFor="pref-digest-frequency" className="block text-xs font-medium text-muted-foreground">Digest frequency</label><select id="pref-digest-frequency"
              value={prefs.digest_frequency}
              onChange={(e) => setPrefs({ ...prefs, digest_frequency: e.target.value })}
              className="mt-1 w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
            >
              <option value="immediate" disabled>Immediate (per event)</option>
              <option value="daily">Daily digest</option>
              <option value="weekly">Weekly digest</option>
              <option value="none">No digest</option>
            </select>
          </div>
          <div>
            <label htmlFor="pref-default-follow-up-interval-days-" className="block text-xs font-medium text-muted-foreground">Default follow-up interval (days)</label><input id="pref-default-follow-up-interval-days-"
              type="number"
              min={1}
              max={60}
              value={prefs.default_followup_days}
              onChange={(e) => setPrefs({ ...prefs, default_followup_days: Number(e.target.value) || 7 })}
              className="mt-1 w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
            />
          </div>
        </section>

        <section className="space-y-4 rounded-2xl border border-border bg-card p-5">
          <h2 className="text-sm font-semibold text-foreground">Quiet Hours &amp; Timezone</h2>
          <div>
            <label htmlFor="pref-timezone" className="block text-xs font-medium text-muted-foreground">Timezone</label><input id="pref-timezone"
              value={prefs.timezone}
              onChange={(e) => setPrefs({ ...prefs, timezone: e.target.value })}
              placeholder="America/New_York or UTC"
              className="mt-1 w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
            />
          </div>
          <label className="flex items-center justify-between text-sm">
            <span>Enable quiet hours</span>
            <input
              type="checkbox"
              checked={prefs.quiet_hours_enabled}
              onChange={(e) => setPrefs({ ...prefs, quiet_hours_enabled: e.target.checked })}
            />
          </label>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor="pref-start-local-" className="block text-xs text-muted-foreground">Start (local)</label><input id="pref-start-local-"
                type="time"
                value={prefs.quiet_start_local}
                onChange={(e) => setPrefs({ ...prefs, quiet_start_local: e.target.value })}
                className="mt-1 w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="pref-end-local-" className="block text-xs text-muted-foreground">End (local)</label><input id="pref-end-local-"
                type="time"
                value={prefs.quiet_end_local}
                onChange={(e) => setPrefs({ ...prefs, quiet_end_local: e.target.value })}
                className="mt-1 w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
              />
            </div>
          </div>
          <div>
            <label htmlFor="pref-quiet-hours-policy" className="block text-xs font-medium text-muted-foreground">Quiet hours policy</label><select id="pref-quiet-hours-policy"
              value={prefs.quiet_hours_policy}
              onChange={(e) => setPrefs({ ...prefs, quiet_hours_policy: e.target.value })}
              className="mt-1 w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
            >
              <option value="defer_optional">Defer optional emails until quiet hours end</option>
              <option value="allow_urgent">Allow urgent interview reminders during quiet hours</option>
            </select>
          </div>
        </section>
      </div>

      <section className="rounded-2xl border border-border bg-card p-5">
        <h2 className="text-sm font-semibold text-foreground">Category Channels</h2>
        <div className="mt-3 divide-y divide-border">
          {CONFIGURABLE_CATEGORIES.map((cat) => {
            const cfg = prefs.category_settings[cat] ?? { in_app: true, email: true };
            return (
              <div key={cat} className="flex items-center justify-between py-2.5 text-sm">
                <span className="font-medium text-foreground">{cat.replaceAll("_", " ")}</span>
                <div className="flex items-center gap-6">
                  <label className="flex items-center gap-2 text-xs text-muted-foreground">
                    <input
                      type="checkbox"
                      checked={cfg.in_app ?? true}
                      onChange={() => toggleCategory(cat, "in_app")}
                    />
                    In-app
                  </label>
                  <label className="flex items-center gap-2 text-xs text-muted-foreground">
                    <input
                      type="checkbox"
                      checked={cfg.email ?? true}
                      onChange={() => toggleCategory(cat, "email")}
                    />
                    Email
                  </label>
                </div>
              </div>
            );
          })}
        </div>
      </section>
    </form>
  );
}
