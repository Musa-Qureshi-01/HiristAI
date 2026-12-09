"use client";

import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { useAuth } from "@clerk/nextjs";
import { Building2, Check, ChevronDown, CircleAlert, Globe2, Plus, Search, X } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";

type Company = {
  id: string;
  name: string;
  normalized_name: string;
  domain: string | null;
  careers_url: string | null;
  region: string | null;
  sectors: string[];
  accepts_india_applicants: boolean;
  relocation_available: boolean;
  career_source_status: "ready" | "pending_adapter" | string;
  enabled: boolean;
  notes: string | null;
  source_id: string | null;
  provider_type: string | null;
  board_token_or_url: string | null;
  source_enabled: boolean;
};

type Draft = Omit<Company, "id" | "normalized_name" | "region" | "career_source_status" | "source_id"> & {
  id?: string;
  source_id?: string | null;
  provider_type: string;
  board_token_or_url: string;
  source_enabled: boolean;
  clear_source: boolean;
  sector_text: string;
  official_domain_reference: string;
  permission_reference: string;
  ats_api_allowed: boolean;
  generic_extraction_json: string;
};

const EMPTY_DRAFT: Draft = {
  name: "", domain: "", careers_url: "", sectors: [], sector_text: "",
  accepts_india_applicants: true, relocation_available: false, enabled: true,
  notes: "", provider_type: "", board_token_or_url: "", source_enabled: true,
  clear_source: false, official_domain_reference: "", permission_reference: "",
  ats_api_allowed: false, generic_extraction_json: "",
};

const API_URL = `${process.env.NEXT_PUBLIC_GATEWAY_URL || "http://localhost:4000"}/api/v1/job-ingestion/admin/companies`;

function fromCompany(company: Company): Draft {
  return {
    id: company.id, source_id: company.source_id, name: company.name, domain: company.domain ?? "",
    careers_url: company.careers_url ?? "", sectors: company.sectors,
    sector_text: company.sectors.join(", "),
    accepts_india_applicants: company.accepts_india_applicants,
    relocation_available: company.relocation_available, enabled: company.enabled,
    notes: company.notes ?? "", provider_type: company.provider_type ?? "",
    board_token_or_url: company.board_token_or_url ?? "",
    source_enabled: company.source_enabled, clear_source: false,
    official_domain_reference: "", permission_reference: "", ats_api_allowed: false,
    generic_extraction_json: "",
  };
}

export function CompanyDirectory() {
  const { getToken, isLoaded, isSignedIn } = useAuth();
  const [companies, setCompanies] = useState<Company[]>([]);
  const [query, setQuery] = useState("");
  const [draft, setDraft] = useState<Draft | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [accessDenied, setAccessDenied] = useState(false);

  const request = useCallback(async (url = API_URL, init?: RequestInit) => {
    const token = await getToken();
    if (!token) throw new Error("Sign in to manage the company directory.");
    const response = await fetch(url, {
      ...init,
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json", ...init?.headers },
      cache: "no-store",
    });
    if (response.status === 403) {
      setAccessDenied(true);
      throw new Error("Your account does not have permission to manage companies.");
    }
    if (!response.ok) {
      const body = await response.json().catch(() => null) as { detail?: string; error?: { message?: string } } | null;
      throw new Error(body?.detail ?? body?.error?.message ?? "The request could not be completed.");
    }
    return response;
  }, [getToken]);

  const loadCompanies = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams();
      if (query.trim()) params.set("q", query.trim());
      const response = await request(`${API_URL}${params.size ? `?${params}` : ""}`);
      setCompanies(await response.json() as Company[]);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load companies.");
    } finally {
      setLoading(false);
    }
  }, [query, request]);

  useEffect(() => {
    if (isLoaded && isSignedIn) void loadCompanies();
    else if (isLoaded) setLoading(false);
  }, [isLoaded, isSignedIn, loadCompanies]);

  const totals = useMemo(() => ({
    all: companies.length,
    ready: companies.filter((company) => company.career_source_status === "ready").length,
    pending: companies.filter((company) => company.career_source_status !== "ready").length,
  }), [companies]);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!draft) return;
    setSaving(true);
    setError(null);
    setNotice(null);
    const sectors = [...new Set(draft.sector_text.split(",").map((item) => item.trim()).filter(Boolean))];
    const payload = {
      name: draft.name.trim(), domain: draft.domain?.trim() || null,
      careers_url: draft.careers_url?.trim() || null, sectors,
      accepts_india_applicants: draft.accepts_india_applicants,
      relocation_available: draft.relocation_available, enabled: draft.enabled,
      notes: draft.notes?.trim() || null,
      provider_type: draft.provider_type || null,
      board_token_or_url: draft.board_token_or_url?.trim() || null,
      source_enabled: draft.source_enabled, clear_source: draft.clear_source,
    };
    try {
      await request(draft.id ? `${API_URL}/${draft.id}` : API_URL, {
        method: draft.id ? "PUT" : "POST", body: JSON.stringify(payload),
      });
      setDraft(null);
      setNotice(draft.id ? "Company updated." : "Company added to the directory.");
      await loadCompanies();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not save the company.");
    } finally {
      setSaving(false);
    }
  }

  async function verifySource() {
    if (!draft?.id) return;
    setSaving(true);
    setError(null);
    setNotice(null);
    let generic_extraction: unknown = undefined;
    if (draft.generic_extraction_json.trim()) {
      try {
        generic_extraction = JSON.parse(draft.generic_extraction_json);
      } catch {
        setError("Generic extraction configuration must be valid JSON.");
        setSaving(false);
        return;
      }
    }
    try {
      const response = await request(`${API_URL}/${draft.id}/verify`, {
        method: "POST",
        body: JSON.stringify({
          official_domain_reference: draft.official_domain_reference.trim(),
          permission_reference: draft.permission_reference.trim(),
          ats_api_allowed: draft.ats_api_allowed,
          ...(generic_extraction === undefined ? {} : { generic_extraction }),
        }),
      });
      const verified = await response.json() as Company;
      setDraft({
        ...fromCompany(verified),
        official_domain_reference: draft.official_domain_reference,
        permission_reference: draft.permission_reference,
        ats_api_allowed: draft.ats_api_allowed,
        generic_extraction_json: draft.generic_extraction_json,
      });
      if (verified.career_source_status === "ready" && verified.source_id) {
        setNotice("Career source verified. Enable daily scans and save the company to activate it.");
      } else {
        const reason = verified.career_validation?.reason;
        setError(reason ? `Career source is not ready: ${reason}.` : "Career source is not ready for scanning.");
      }
      await loadCompanies();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not verify the career source.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <main className="mx-auto min-h-screen max-w-7xl px-5 py-8 md:px-8 md:py-12">
      <header className="mb-10 flex flex-wrap items-center justify-between gap-4 border-b border-border pb-5">
        <div>
          <a href="/" className="wordmark">Hirist<span className="italic">AI</span></a>
          <p className="mt-2 text-sm text-muted-foreground">Admin workspace · Company directory</p>
        </div>
        <Button onClick={() => { setError(null); setDraft({ ...EMPTY_DRAFT }); }}>
          <Plus aria-hidden="true" /> Add company
        </Button>
      </header>

      <div className="mb-7 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="mb-2 text-xs font-semibold uppercase tracking-[0.16em] text-primary">Career search sources</p>
          <h1 className="heading-sub">Company directory</h1>
          <p className="mt-2 max-w-2xl text-sm text-muted-foreground">
            Maintain tech employers that welcome applicants from India. Supported career feeds are scanned daily; unsupported platforms stay pending until an adapter is available.
          </p>
        </div>
        <Button variant="outline" onClick={() => void loadCompanies()} disabled={loading}>
          {loading ? "Refreshing…" : "Refresh directory"}
        </Button>
      </div>

      <div className="mb-6 grid gap-3 sm:grid-cols-3">
        <Metric label="Companies" value={totals.all} icon={<Building2 aria-hidden="true" />} />
        <Metric label="Ready to scan" value={totals.ready} icon={<Check aria-hidden="true" />} />
        <Metric label="Pending adapter" value={totals.pending} icon={<CircleAlert aria-hidden="true" />} />
      </div>

      {notice && <p role="status" className="mb-4 rounded-lg border border-success/30 bg-success-bg p-3 text-sm text-success">{notice}</p>}
      {error && <p role="alert" className="mb-4 rounded-lg border border-destructive/30 bg-destructive-bg p-3 text-sm text-destructive">{error}</p>}
      {accessDenied && <p className="mb-4 text-xs text-muted-foreground">Admin access is enforced by the API for every directory change.</p>}

      <div className="mb-4 flex flex-col gap-3 sm:flex-row">
        <label className="relative flex-1">
          <Search aria-hidden="true" className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input className="pl-10" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search company names" aria-label="Search company names" />
        </label>
        <Button variant="outline" onClick={() => void loadCompanies()} disabled={loading}>Search</Button>
      </div>

      <div className="space-y-3">
        {loading ? <Card className="p-8 text-center text-sm text-muted-foreground">Loading company directory…</Card>
          : companies.length === 0 ? <Card className="p-8 text-center text-sm text-muted-foreground">{error ? "The directory is unavailable." : "No companies match this search."}</Card>
            : companies.map((company) => (
              <Card key={company.id} className="p-5 transition-colors hover:border-border-strong">
                <div className="flex flex-col justify-between gap-4 md:flex-row md:items-center">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="text-base font-semibold">{company.name}</h2>
                      <Badge variant={company.enabled ? "success" : "outline"}>{company.enabled ? "Active" : "Paused"}</Badge>
                      <Badge variant={company.career_source_status === "ready" ? "info" : "warning"}>
                        {company.career_source_status === "ready" ? `Ready · ${company.provider_type}` : "Pending adapter"}
                      </Badge>
                      {company.source_id && !company.source_enabled && <Badge variant="outline">Source paused</Badge>}
                    </div>
                    <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted-foreground">
                      {company.domain && <span className="inline-flex items-center gap-1.5"><Globe2 className="size-3.5" aria-hidden="true" />{company.domain}</span>}
                      {company.careers_url && <a className="truncate text-primary underline" href={company.careers_url} target="_blank" rel="noreferrer">Career site</a>}
                      {company.accepts_india_applicants && <span>India applicants</span>}
                      {company.relocation_available && <span>Relocation</span>}
                    </div>
                    {!!company.sectors.length && <div className="mt-3 flex flex-wrap gap-1.5">{company.sectors.map((sector) => <Badge key={sector} variant="outline">{sector}</Badge>)}</div>}
                  </div>
                  <Button variant="outline" size="sm" onClick={() => { setError(null); setDraft(fromCompany(company)); }}>Edit company <ChevronDown aria-hidden="true" /></Button>
                </div>
              </Card>
            ))}
      </div>

      {draft && (
        <div className="fixed inset-0 z-50 flex justify-end bg-black/35" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget && !saving) setDraft(null); }}>
          <section role="dialog" aria-modal="true" aria-labelledby="company-form-title" className="h-full w-full max-w-2xl overflow-y-auto border-l border-border bg-background p-5 shadow-2xl md:p-8">
            <div className="mb-6 flex items-start justify-between gap-3">
              <div><p className="text-xs font-semibold uppercase tracking-[0.16em] text-primary">Directory record</p><h2 id="company-form-title" className="mt-1 text-2xl font-semibold">{draft.id ? "Edit company" : "Add company"}</h2></div>
              <Button variant="ghost" size="icon" aria-label="Close company form" onClick={() => setDraft(null)} disabled={saving}><X aria-hidden="true" /></Button>
            </div>
            <form className="space-y-5" onSubmit={(event) => void save(event)}>
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Company name"><Input required minLength={2} maxLength={255} value={draft.name} onChange={(event) => setDraft({ ...draft, name: event.target.value })} /></Field>
                <Field label="Website domain"><Input placeholder="company.com" value={draft.domain ?? ""} onChange={(event) => setDraft({ ...draft, domain: event.target.value })} /></Field>
              </div>
              <Field label="Career page URL"><Input type="url" placeholder="https://company.com/careers" value={draft.careers_url ?? ""} onChange={(event) => setDraft({ ...draft, careers_url: event.target.value })} /></Field>
              <Field label="Sector tags" hint="Separate multiple sectors with commas."><Input placeholder="SaaS, Developer Tools" value={draft.sector_text} onChange={(event) => setDraft({ ...draft, sector_text: event.target.value })} /></Field>

              <div className="rounded-xl border border-border bg-surface-subtle p-4">
                <div className="mb-3"><h3 className="font-semibold">Career source adapter</h3><p className="text-sm text-muted-foreground">Unknown or unsupported platforms remain pending and are not scanned.</p></div>
                <div className="grid gap-4 sm:grid-cols-2">
                  <Field label="Supported platform"><Select value={draft.provider_type} onChange={(event) => setDraft({ ...draft, provider_type: event.target.value })}><option value="">Pending adapter</option><option value="greenhouse">Greenhouse</option><option value="lever">Lever</option><option value="ashby">Ashby</option><option value="generic_career">Generic career page</option><option value="jobspy">JobSpy</option></Select></Field>
                  <Field label="Board token or feed URL"><Input value={draft.board_token_or_url ?? ""} onChange={(event) => setDraft({ ...draft, board_token_or_url: event.target.value })} placeholder="Board token or public feed URL" disabled={!draft.provider_type} /></Field>
                </div>
                {draft.source_id && <label className="mt-3 flex items-center gap-2 text-sm"><input type="checkbox" checked={draft.source_enabled} onChange={(event) => setDraft({ ...draft, source_enabled: event.target.checked })} /> Enable daily scans for this source</label>}
              </div>

              {draft.id && (
                <div className="space-y-3 rounded-xl border border-border p-4">
                  <div><h3 className="font-semibold">Verify career source</h3><p className="text-sm text-muted-foreground">Use an auditable domain record and permission reference. Generic pages also need a bounded extraction configuration.</p></div>
                  <Field label="Official domain reference"><Input value={draft.official_domain_reference} onChange={(event) => setDraft({ ...draft, official_domain_reference: event.target.value })} placeholder="Operator record or approval reference" /></Field>
                  <Field label="Permission reference"><Input value={draft.permission_reference} onChange={(event) => setDraft({ ...draft, permission_reference: event.target.value })} placeholder="Collection permission record" /></Field>
                  <Toggle label="ATS API access is permitted" checked={draft.ats_api_allowed} onChange={(value) => setDraft({ ...draft, ats_api_allowed: value })} />
                  <Field label="Generic extraction JSON" hint="Optional. Use only a reviewed declarative strategy."><textarea className="min-h-28 w-full rounded-[var(--btn-radius)] border border-input bg-surface px-3.5 py-3 font-mono text-xs text-foreground placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring" value={draft.generic_extraction_json} onChange={(event) => setDraft({ ...draft, generic_extraction_json: event.target.value })} placeholder='{"strategies":[{"kind":"browser","rows":".job","title":"h2","url":"a","total":"#count"}]}' /></Field>
                  <Button type="button" variant="outline" onClick={() => void verifySource()} disabled={saving || !draft.careers_url}>Verify career source</Button>
                </div>
              )}

              <div className="space-y-3 rounded-xl border border-border p-4">
                <Toggle label="Accepts applicants from India" checked={draft.accepts_india_applicants} onChange={(value) => setDraft({ ...draft, accepts_india_applicants: value })} />
                <Toggle label="Relocation may be available" checked={draft.relocation_available} onChange={(value) => setDraft({ ...draft, relocation_available: value })} />
                <Toggle label="Company is active in the directory" checked={draft.enabled} onChange={(value) => setDraft({ ...draft, enabled: value })} />
              </div>
              <Field label="Admin notes"><textarea className="min-h-24 w-full rounded-[var(--btn-radius)] border border-input bg-surface px-3.5 py-3 text-sm text-foreground placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring" value={draft.notes ?? ""} onChange={(event) => setDraft({ ...draft, notes: event.target.value })} maxLength={2000} placeholder="Verification details, role coverage, or adapter notes" /></Field>
              {draft.source_id && <button type="button" className="text-sm text-destructive underline" onClick={() => setDraft({ ...draft, clear_source: !draft.clear_source, provider_type: "", board_token_or_url: "" })}>{draft.clear_source ? "Keep existing source" : "Remove source configuration"}</button>}
              <div className="flex justify-end gap-2 border-t border-border pt-5"><Button variant="outline" type="button" onClick={() => setDraft(null)} disabled={saving}>Cancel</Button><Button type="submit" disabled={saving}>{saving ? "Saving…" : draft.id ? "Save changes" : "Add company"}</Button></div>
            </form>
          </section>
        </div>
      )}
    </main>
  );
}

function Metric({ label, value, icon }: { label: string; value: number; icon: React.ReactNode }) {
  return <Card className="flex items-center justify-between p-4"><div><p className="text-sm text-muted-foreground">{label}</p><p className="mt-1 text-2xl font-semibold">{value}</p></div><span className="rounded-lg bg-muted p-2.5 text-primary">{icon}</span></Card>;
}

function Field({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return <label className="block space-y-1.5 text-sm font-medium">{label}{children}{hint && <span className="block text-xs font-normal text-muted-foreground">{hint}</span>}</label>;
}

function Toggle({ label, checked, onChange }: { label: string; checked: boolean; onChange: (value: boolean) => void }) {
  return <label className="flex items-center justify-between gap-4 text-sm"><span>{label}</span><input type="checkbox" checked={checked} onChange={(event) => onChange(event.target.checked)} className="size-4 accent-primary" /></label>;
}
