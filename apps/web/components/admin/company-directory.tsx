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
  registry_domain_configured: boolean;
  careers_url: string | null;
  region: string | null;
  sectors: string[];
  accepts_india_applicants: boolean;
  relocation_available: boolean;
  career_source_status: string;
  enabled: boolean;
  notes: string | null;
  source_id: string | null;
  provider_type: string | null;
  board_token_or_url: string | null;
  source_enabled: boolean;
  source_eligible: boolean;
  configuration_version: number | null;
  india_technical_only: boolean;
  metadata_only: boolean;
  career_validation: {
    reason?: string;
    domain_reference?: string;
    permission?: { reference?: string; ats_api_allowed?: boolean };
    source_hint?: { provider: string; token: string };
  } | null;
};

type Draft = Omit<
  Company,
  "id" | "normalized_name" | "region" | "career_source_status" | "source_id" | "career_validation" |
  "registry_domain_configured" | "source_eligible" | "configuration_version"
> & {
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
  notes: "", provider_type: "", board_token_or_url: "", source_enabled: false, india_technical_only: false, metadata_only: false,
  clear_source: false, official_domain_reference: "", permission_reference: "",
  ats_api_allowed: false, generic_extraction_json: "",
};

const API_URL = `${process.env.NEXT_PUBLIC_GATEWAY_URL || "http://localhost:4000"}/api/v1/job-ingestion/admin/companies`;

const VALIDATION_REASONS: Record<string, string> = {
  access_blocked: "The employer site blocked or rate-limited the request. Confirm an approved careers URL.",
  ats_access_blocked: "The ATS feed blocked or rate-limited the request. Confirm the approved feed with the employer.",
  ats_board_already_registered: "This board already has a scan source. Review the existing source before adding another.",
  ats_board_hint_mismatch: "The board found on the employer site differs from the saved adapter or token.",
  ats_permission_required: "Confirm that your permission record allows ATS API access.",
  ambiguous_ats_board: "The employer site links to multiple boards. Save a careers page for the intended board.",
  careers_page_missing: "The saved careers page was not found. Check its URL.",
  destination_policy_denied: "The careers page or a redirect failed destination checks. Check the employer’s official URL.",
  generic_extraction_required: "No supported ATS was found. Provide a reviewed extraction strategy or an official ATS link.",
  invalid_generic_configuration: "Review the generic extraction configuration.",
  metadata_only_provider_unsupported: "Metadata-only collection requires a Greenhouse or Lever source.",
  unrelated_careers_url: "The saved careers URL could not be matched to the employer domain or a supported ATS.",
  unexpected_ats_response: "The ATS returned an unexpected feed format. Confirm the board token and feed URL.",
  unrecognized_ats_redirect: "The careers page redirects to an unsupported destination. Confirm the official careers URL.",
  unsubstantiated_ats_board: "HiristAI could not confirm the board from the employer site. Check the careers URL and board token.",
  validation_unavailable: "HiristAI could not complete the source check. Check the careers URL and retry verification.",
};

function sourceStage(company: Company) {
  if (company.career_source_status === "quarantined") return "Needs review";
  if (company.career_source_status !== "ready" || !company.source_id) return "Pending adapter";
  return company.source_eligible && company.source_enabled ? "Ready to scan" : "Verified";
}

function sourceBlockers(company: Company, stage: ReturnType<typeof sourceStage>) {
  const blockers = [];
  if (!company.enabled) blockers.push("Resume the company to allow scanning.");
  if (stage === "Ready to scan") return blockers;
  if (stage === "Verified") {
    if (!company.source_enabled) blockers.push("Enable daily scans for this verified source.");
    if (company.enabled && !company.source_eligible) blockers.push("Review source eligibility and verify the saved settings again.");
    return blockers;
  }

  const validation = company.career_validation;
  if (!company.registry_domain_configured) blockers.push("Save the official website domain.");
  else if (!validation?.domain_reference?.trim()) blockers.push("Add a reference for the official domain.");
  if (!validation?.permission?.reference?.trim()) blockers.push("Record permission to collect and display listings.");
  const reason = validation?.reason && VALIDATION_REASONS[validation.reason];
  if (reason) blockers.push(reason);
  if (!blockers.length) blockers.push("Verify the saved career source settings.");
  return blockers;
}

function fromCompany(company: Company): Draft {
  const savedAdapter = company.career_validation?.source_hint;
  return {
    id: company.id, source_id: company.source_id, name: company.name, domain: company.domain ?? "",
    careers_url: company.careers_url ?? "", sectors: company.sectors,
    sector_text: company.sectors.join(", "),
    accepts_india_applicants: company.accepts_india_applicants,
    relocation_available: company.relocation_available, enabled: company.enabled,
    notes: company.notes ?? "", provider_type: savedAdapter?.provider ?? company.provider_type ?? "",
    board_token_or_url: savedAdapter?.token ?? company.board_token_or_url ?? "",
    source_enabled: company.source_enabled, clear_source: false,
    official_domain_reference: company.career_validation?.domain_reference ?? "",
    permission_reference: company.career_validation?.permission?.reference ?? "",
    ats_api_allowed: company.career_validation?.permission?.ats_api_allowed ?? false,
    india_technical_only: company.india_technical_only,
    metadata_only: company.metadata_only,
    generic_extraction_json: "",
  };
}

function verificationSettings(draft: Draft) {
  return [draft.name.trim(), draft.domain?.trim() || "", draft.careers_url?.trim() || "",
    draft.provider_type, draft.board_token_or_url.trim(), draft.enabled, draft.clear_source, draft.metadata_only];
}

export function CompanyDirectory() {
  const { getToken, isLoaded, isSignedIn } = useAuth();
  const [companies, setCompanies] = useState<Company[]>([]);
  const [query, setQuery] = useState("");
  const [draft, setDraft] = useState<Draft | null>(null);
  const [savedCompany, setSavedCompany] = useState<Company | null>(null);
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
      const body = await response.json().catch(() => null) as {
        detail?: string | { loc?: (string | number)[]; msg?: string }[];
        error?: { message?: string };
      } | null;
      const detail = body?.detail;
      const message = Array.isArray(detail) ? detail.map(({ loc, msg }) => {
        const field = String(loc?.at(-1) ?? "").replaceAll("_", " ");
        return [field, msg].filter(Boolean).join(" — ");
      }).filter(Boolean).join(". ") : detail;
      throw new Error(message || body?.error?.message || "The request could not be completed.");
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

  const rows = useMemo(() => companies.map((company) => ({ company, stage: sourceStage(company) } as const)), [companies]);
  const ready = rows.filter(({ stage }) => stage === "Ready to scan").length;
  const verified = rows.filter(({ stage }) => stage === "Verified").length;
  const savedSettings = savedCompany ? verificationSettings(fromCompany(savedCompany)) : [];
  const settingsChanged = draft && savedCompany && verificationSettings(draft).some(
    (value, index) => value !== savedSettings[index],
  );
  let verificationBlocker = "";
  if (draft?.id) {
    if (settingsChanged) verificationBlocker = "Save your changes before verifying the career source.";
    else if (!savedCompany?.enabled) verificationBlocker = "Resume and save the company before verification.";
    else if (!savedCompany.registry_domain_configured) verificationBlocker = "Save the official website domain before verification.";
    else if (!draft.official_domain_reference.trim()) verificationBlocker = "Enter the official domain reference.";
    else if (!draft.permission_reference.trim()) verificationBlocker = "Enter a permission reference before verification.";
    else if (draft.provider_type && draft.provider_type !== "generic_career" && !draft.ats_api_allowed) {
      verificationBlocker = "Confirm that the permission record allows ATS API access.";
    }
  }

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
      source_enabled: settingsChanged ? false : draft.source_enabled, clear_source: draft.clear_source,
      metadata_only: draft.metadata_only,
    };
    try {
      const response = await request(draft.id ? `${API_URL}/${draft.id}` : API_URL, {
        method: draft.id ? "PUT" : "POST", body: JSON.stringify(payload),
      });
      const saved = await response.json() as Company;
      await loadCompanies();
      setSavedCompany(saved);
      setDraft({
        ...fromCompany(saved),
        official_domain_reference: draft.official_domain_reference,
        permission_reference: draft.permission_reference,
        ats_api_allowed: draft.ats_api_allowed,
        india_technical_only: draft.india_technical_only,
        generic_extraction_json: draft.generic_extraction_json,
      });
      setNotice(draft.id ? "Company settings saved." : "Company added to the directory.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not save the company.");
    } finally {
      setSaving(false);
    }
  }

  async function verifySource() {
    if (!draft?.id || !savedCompany || verificationBlocker) return;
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
      const expectedVersion = savedCompany.configuration_version;
      const response = await request(`${API_URL}/${draft.id}/verify`, {
        method: "POST",
        body: JSON.stringify({
          official_domain_reference: draft.official_domain_reference.trim(),
          permission_reference: draft.permission_reference.trim(),
          ats_api_allowed: draft.ats_api_allowed,
          ...(draft.provider_type === "generic_career" ? {} : { india_technical_only: draft.india_technical_only }),
          ...(expectedVersion ? { expected_configuration_version: expectedVersion } : {}),
          ...(generic_extraction === undefined ? {} : { generic_extraction }),
        }),
      });
      const result = await response.json() as Company;
      const stage = sourceStage(result);
      setCompanies((current) => current.map((company) => company.id === result.id ? result : company));
      setSavedCompany(result);
      setDraft({
        ...fromCompany(result),
        india_technical_only: stage === "Verified" ? result.india_technical_only : draft.india_technical_only,
        generic_extraction_json: draft.generic_extraction_json,
      });
      if (stage === "Verified") {
        setNotice("Career source verified. Enable daily scans and save the company to activate it.");
      } else {
        setError(sourceBlockers(result, stage).join(" "));
      }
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
        <Button onClick={() => { setError(null); setNotice(null); setSavedCompany(null); setDraft({ ...EMPTY_DRAFT }); }}>
          <Plus aria-hidden="true" /> Add company
        </Button>
      </header>

      <div className="mb-7 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="mb-2 text-xs font-semibold uppercase tracking-[0.16em] text-primary">Career search sources</p>
          <h1 className="heading-sub">Company directory</h1>
          <p className="mt-2 max-w-2xl text-sm text-muted-foreground">
            Verify each career source with a documented permission record. Enable daily scans once the source is verified.
          </p>
        </div>
        <Button variant="outline" onClick={() => void loadCompanies()} disabled={loading}>
          {loading ? "Refreshing…" : "Refresh directory"}
        </Button>
      </div>

      <div className="mb-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Metric label="Companies" value={rows.length} icon={<Building2 aria-hidden="true" />} />
        <Metric label="Pending or blocked" value={rows.length - ready - verified} icon={<CircleAlert aria-hidden="true" />} />
        <Metric label="Verified, awaiting scans" value={verified} icon={<Check aria-hidden="true" />} />
        <Metric label="Ready to scan" value={ready} icon={<Search aria-hidden="true" />} />
      </div>

      {!draft && notice && <p role="status" className="mb-4 rounded-lg border border-success/30 bg-success-bg p-3 text-sm text-success">{notice}</p>}
      {!draft && error && <p role="alert" className="mb-4 rounded-lg border border-destructive/30 bg-destructive-bg p-3 text-sm text-destructive">{error}</p>}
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
          : rows.length === 0 ? <Card className="p-8 text-center text-sm text-muted-foreground">{error ? "The directory is unavailable." : "No companies match this search."}</Card>
            : rows.map(({ company, stage }) => (
              <Card key={company.id} className="p-5 transition-colors hover:border-border-strong">
                <div className="flex flex-col justify-between gap-4 md:flex-row md:items-center">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="text-base font-semibold">{company.name}</h2>
                      <Badge variant={company.enabled ? "success" : "outline"}>{company.enabled ? "Active" : "Paused"}</Badge>
                      <Badge variant={stage === "Ready to scan" ? "success" : stage === "Verified" ? "info" : "warning"}>
                        {stage}
                      </Badge>
                    </div>
                    <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted-foreground">
                      {company.domain && <span className="inline-flex items-center gap-1.5"><Globe2 className="size-3.5" aria-hidden="true" />{company.domain}</span>}
                      {company.careers_url && <a className="truncate text-primary underline" href={company.careers_url} target="_blank" rel="noreferrer">Career site</a>}
                      {company.accepts_india_applicants && <span>India applicants</span>}
                      {company.relocation_available && <span>Relocation</span>}
                      {company.career_validation?.source_hint ? (
                        <span>
                          <span className="capitalize">{company.career_validation.source_hint.provider}</span>
                          {` · ${company.career_validation.source_hint.token}`}
                        </span>
                      ) : company.provider_type && <span className="capitalize">{company.provider_type.replaceAll("_", " ")}</span>}
                      {company.india_technical_only && <span>India-only technical openings</span>}
                      {company.metadata_only && <span>Metadata-only listings</span>}
                    </div>
                    {stage !== "Ready to scan" && (
                      <ul className="mt-2 space-y-1 text-sm text-muted-foreground">
                        {sourceBlockers(company, stage).map((blocker) => <li key={blocker}>{blocker}</li>)}
                      </ul>
                    )}
                    {!!company.sectors.length && <div className="mt-3 flex flex-wrap gap-1.5">{company.sectors.map((sector) => <Badge key={sector} variant="outline">{sector}</Badge>)}</div>}
                  </div>
                  <Button variant="outline" size="sm" onClick={() => { setError(null); setNotice(null); setSavedCompany(company); setDraft(fromCompany(company)); }}>Edit company <ChevronDown aria-hidden="true" /></Button>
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
            {notice && <p role="status" className="mb-4 rounded-lg border border-success/30 bg-success-bg p-3 text-sm text-success">{notice}</p>}
            {error && <p role="alert" className="mb-4 rounded-lg border border-destructive/30 bg-destructive-bg p-3 text-sm text-destructive">{error}</p>}
            <form className="space-y-5" onSubmit={(event) => void save(event)}>
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Company name"><Input required minLength={2} maxLength={255} value={draft.name} onChange={(event) => setDraft({ ...draft, name: event.target.value })} /></Field>
                <Field label="Website domain"><Input placeholder="company.com" value={draft.domain ?? ""} onChange={(event) => setDraft({ ...draft, domain: event.target.value })} /></Field>
              </div>
              <Field label="Career page URL"><Input type="url" placeholder="https://company.com/careers" value={draft.careers_url ?? ""} onChange={(event) => setDraft({ ...draft, careers_url: event.target.value })} /></Field>
              <Field label="Sector tags" hint="Separate multiple sectors with commas."><Input placeholder="SaaS, Developer Tools" value={draft.sector_text} onChange={(event) => setDraft({ ...draft, sector_text: event.target.value })} /></Field>

              <div className="rounded-xl border border-border bg-surface-subtle p-4">
                <div className="mb-3"><h3 className="font-semibold">Career source adapter</h3><p className="text-sm text-muted-foreground">Save your adapter and board token before verifying the source.</p></div>
                <div className="grid gap-4 sm:grid-cols-2">
                  <Field label="Supported platform"><Select value={draft.provider_type} onChange={(event) => setDraft({ ...draft, provider_type: event.target.value, board_token_or_url: "" })}><option value="">Detect during verification</option><option value="greenhouse">Greenhouse</option><option value="lever">Lever</option><option value="ashby">Ashby</option><option value="generic_career">Generic career page</option></Select></Field>
                  <Field label="Board token or feed URL"><Input value={draft.board_token_or_url ?? ""} onChange={(event) => setDraft({ ...draft, board_token_or_url: event.target.value })} placeholder="Board token or public feed URL" disabled={!draft.provider_type} /></Field>
                </div>
                <div className="mt-3">
                  <Toggle label="Metadata-only listings" checked={draft.metadata_only} disabled={Boolean(draft.source_id)}
                    onChange={(value) => setDraft({ ...draft, metadata_only: value })} />
                  <p className="text-xs text-muted-foreground">For Greenhouse and Lever, retain and display only the title, company, location, and official Apply link for India-based technical openings.</p>
                </div>
                {savedCompany?.source_eligible && (
                  <label className="mt-3 flex items-center gap-2 text-sm">
                    <input type="checkbox" checked={!settingsChanged && draft.source_enabled} disabled={saving || Boolean(settingsChanged)} onChange={(event) => setDraft({ ...draft, source_enabled: event.target.checked })} />
                    Enable daily scans for this source
                  </label>
                )}
              </div>

              {draft.id && (
                <div className="space-y-3 rounded-xl border border-border p-4">
                  <div><h3 className="font-semibold">Verify career source</h3><p className="text-sm text-muted-foreground">Verify the saved source using a domain record and permission to collect and display listings. Enable scanning separately.</p></div>
                  <Field label="Official domain reference"><Input maxLength={512} value={draft.official_domain_reference} onChange={(event) => setDraft({ ...draft, official_domain_reference: event.target.value })} placeholder="Official careers page or operator record" /></Field>
                  <Field label="Permission reference"><Input maxLength={512} value={draft.permission_reference} onChange={(event) => setDraft({ ...draft, permission_reference: event.target.value })} placeholder="Collection and display approval record" /></Field>
                  <Toggle label="ATS API access is permitted" checked={draft.ats_api_allowed} onChange={(value) => setDraft({ ...draft, ats_api_allowed: value })} />
                  {draft.provider_type !== "generic_career" && (
                    <div>
                      <Toggle label="India-only technical openings" checked={draft.metadata_only || draft.india_technical_only} disabled={draft.metadata_only} onChange={(value) => setDraft({ ...draft, india_technical_only: value })} />
                      <p className="text-xs text-muted-foreground">Save this filter when verifying an ATS feed. It includes technical roles based in India or explicitly open to remote workers in India.</p>
                    </div>
                  )}
                  <Field label="Generic extraction JSON" hint="Optional. Use only a reviewed declarative strategy."><textarea className="min-h-28 w-full rounded-[var(--btn-radius)] border border-input bg-surface px-3.5 py-3 font-mono text-xs text-foreground placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring" value={draft.generic_extraction_json} onChange={(event) => setDraft({ ...draft, generic_extraction_json: event.target.value })} placeholder='{"strategies":[{"kind":"browser","rows":".job","title":"h2","url":"a","total":"#count"}]}' /></Field>
                  <Button type="button" variant="outline" onClick={() => void verifySource()} disabled={saving || Boolean(verificationBlocker)} aria-describedby={verificationBlocker ? "company-verification-blocker" : undefined}>Verify career source</Button>
                  {verificationBlocker && <p id="company-verification-blocker" className="text-sm text-muted-foreground">{verificationBlocker}</p>}
                </div>
              )}

              <div className="space-y-3 rounded-xl border border-border p-4">
                <Toggle label="Accepts applicants from India" checked={draft.accepts_india_applicants} onChange={(value) => setDraft({ ...draft, accepts_india_applicants: value })} />
                <Toggle label="Relocation may be available" checked={draft.relocation_available} onChange={(value) => setDraft({ ...draft, relocation_available: value })} />
                <Toggle label="Company is active in the directory" checked={draft.enabled} onChange={(value) => setDraft({ ...draft, enabled: value })} />
              </div>
              <Field label="Admin notes"><textarea className="min-h-24 w-full rounded-[var(--btn-radius)] border border-input bg-surface px-3.5 py-3 text-sm text-foreground placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring" value={draft.notes ?? ""} onChange={(event) => setDraft({ ...draft, notes: event.target.value })} maxLength={2000} placeholder="Verification details, role coverage, or adapter notes" /></Field>
              {draft.source_id && savedCompany && <button type="button" className="text-sm text-destructive underline" onClick={() => {
                const savedAdapter = fromCompany(savedCompany);
                setDraft({
                  ...draft, clear_source: !draft.clear_source,
                  provider_type: draft.clear_source ? savedAdapter.provider_type : "",
                  board_token_or_url: draft.clear_source ? savedAdapter.board_token_or_url : "",
                });
              }}>{draft.clear_source ? "Keep existing source" : "Remove source configuration"}</button>}
              <div className="flex justify-end gap-2 border-t border-border pt-5"><Button variant="outline" type="button" onClick={() => setDraft(null)} disabled={saving}>Close</Button><Button type="submit" disabled={saving}>{saving ? "Saving…" : draft.id ? "Save company settings" : "Add company"}</Button></div>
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

function Toggle({ label, checked, disabled, onChange }: { label: string; checked: boolean; disabled?: boolean; onChange: (value: boolean) => void }) {
  return <label className="flex items-center justify-between gap-4 text-sm"><span>{label}</span><input type="checkbox" checked={checked} disabled={disabled} onChange={(event) => onChange(event.target.checked)} className="size-4 accent-primary" /></label>;
}
