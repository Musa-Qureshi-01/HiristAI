"use client";

import {useUnsavedChanges} from "@/lib/use-workspace-state";
import Link from "next/link";
import {workspaceLink,routes} from "@/config/workspaces";
import {useJobSelection} from "@/lib/use-job-selection";
import {useWorkspaceApi} from "@/lib/use-workspace-api";
import {RequestNotice} from "@/components/request-notice";
import { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  applyTailoringRunUrl,
  assessResumeUrl,
  coverLetterDetailUrl,
  coverLettersUrl,
  downloadArtifactUrl,
  exportCoverLetterUrl,
  exportResumeUrl,
  importMasterResumeUrl,
  patchSuggestionUrl,
  restoreVersionUrl,
  resumeDetailUrl,
  resumesListUrl,
  resumeTemplatesUrl,
  resumeVersionsUrl,
  tailorResumeUrl,
  approveVersionUrl,
} from "../api/client";
import type {
  AssessmentResult,
  CoverLetter,
  DocumentArtifact,
  ResumeDetail,
  ResumeListItem,
  ResumeTemplateItem,
  ResumeVersion,
  TailoringRun,
} from "../types";

export function ResumeStudio() {
  const {authFetch,problem,setProblem}=useWorkspaceApi();
  const [resumes, setResumes] = useState<ResumeListItem[]>([]);
  const [templates, setTemplates] = useState<ResumeTemplateItem[]>([]);
  const [active, setActive] = useState<ResumeDetail | null>(null);
  const [versions, setVersions] = useState<ResumeVersion[]>([]);
  const {jobs,selectedJobId,setSelectedJobId}=useJobSelection(authFetch);
  const [tailorRun, setTailorRun] = useState<TailoringRun | null>(null);
  const [assessment, setAssessment] = useState<AssessmentResult | null>(null);
  const [artifact, setArtifact] = useState<DocumentArtifact | null>(null);
  const [coverLetter, setCoverLetter] = useState<CoverLetter | null>(null);
  const [undoStack, setUndoStack] = useState<Record<string, any>[]>([]);
  const [redoStack, setRedoStack] = useState<Record<string, any>[]>([]);
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);



  const [failed,setFailed]=useState(false);
 const [letterDirty,setLetterDirty]=useState(false);
 const [loading,setLoading]=useState(true);
 useUnsavedChanges(dirty||letterDirty);
 function switchDocument(doc:ResumeDetail){
 setActive(doc);setUndoStack([]);setRedoStack([]);setVersions([]);setTailorRun(null);setAssessment(null);setArtifact(null);setCoverLetter(null);setStatusMsg(null);
 }
 const loadLibrary = useCallback(async (initial=false) => {
    const [rRes, tRes] = await Promise.all([
      authFetch(resumesListUrl()),
      authFetch(resumeTemplatesUrl()),

    ]);
    if (rRes.ok) {
      const list = (await rRes.json()) as ResumeListItem[];
      setResumes(list);
      if (list[0] && initial) {
        const dRes = await authFetch(resumeDetailUrl(list[0].id));
        if(dRes.ok){const doc=await dRes.json();setActive(prev=>prev??doc)}
      }
    }
    if (tRes.ok) setTemplates(await tRes.json());

  }, [authFetch]);

  useEffect(() => {
    void loadLibrary(true).finally(()=>setLoading(false));
  }, [loadLibrary]);

  const loadVersions = useCallback(
    async (id: string) => {
      const res = await authFetch(resumeVersionsUrl(id));
      if (res.ok) setVersions(await res.json());
    },
    [authFetch],
  );

  useEffect(() => {
    if (active?.id) void loadVersions(active.id);
  }, [active?.id, loadVersions]);

  async function selectResume(id: string) {
    setBusy("select");
 const res=await authFetch(resumeDetailUrl(id));if(res.ok)switchDocument(await res.json());setBusy(null);
  }

  async function handleImportMaster() {
    setBusy("import");
    setStatusMsg(null);
    const res = await authFetch(importMasterResumeUrl(), { method: "POST" });
    if (res.ok) {
      const created = (await res.json()) as ResumeDetail;
      switchDocument(created);
      await loadLibrary();
      setStatusMsg("Imported Master Resume from parsed candidate evidence.");
    } else {
      setStatusMsg("Could not import Master Resume.");
    }
    setBusy(null);
  }

  async function handleCreateBlank() {
    setBusy("create");
    const res = await authFetch(resumesListUrl(), {
      method: "POST",
      body: JSON.stringify({ title: "New Tailored Resume", is_master: false, template_id: "onyx" }),
    });
    if (res.ok) {
      switchDocument(await res.json());
      await loadLibrary();
    }
    setBusy(null);
  }

  async function savePatch(
    nextContent: Record<string, any>,
    extra?: { template_id?: string; locked_sections?: string[]; title?: string },
  ) {
    if (!active) return;
    setBusy("save");setProblem("");
    const res = await authFetch(resumeDetailUrl(active.id), {
      method: "PATCH",
      body: JSON.stringify({
        content_json: nextContent,
        template_id: extra?.template_id,
        locked_sections: extra?.locked_sections,
        title: extra?.title,
        expected_version_lock: active.version_lock,
      }),
    });
    if (res.ok) {
      const updated = (await res.json()) as ResumeDetail;
      setActive(updated);setDirty(false);setFailed(false);setAssessment(null);setTailorRun(null);
      await loadVersions(updated.id);
      setStatusMsg(`Saved v${updated.current_version?.version_number ?? ""}`);
    } else {
 setFailed(true);setStatusMsg(res.status===409?"Another version was saved. Copy your edits before reloading to compare changes.":"Changes couldn't be saved. Retry with Save version.");
    }
    setBusy(null);
  }

  function mutateContent(updater: (draft: Record<string, any>) => void) {
    if (!active?.current_version) return;
    const prev = structuredClone(active.current_version.content_json);
    const next = structuredClone(prev);
    updater(next);
    setUndoStack((s) => [...s.slice(-14), prev]);
    setRedoStack([]);
    setActive({
      ...active,
      current_version: { ...active.current_version, content_json: next },
    });
    setDirty(true);
  }

  useEffect(() => {
    if (failed || !dirty || !active?.current_version || busy !== null) return;
    const t = setTimeout(() => {
      void savePatch(active.current_version!.content_json);
    }, 1500);
    return () => clearTimeout(t);
  }, [dirty, active, busy,failed]);

  async function handleUndo() {
    if (!active?.current_version || undoStack.length === 0) return;
    const prev = undoStack[undoStack.length - 1];
    if (!prev) return;
    setRedoStack((r) => [...r, active.current_version!.content_json]);
    setUndoStack((s) => s.slice(0, -1));
    await savePatch(prev);
  }

  async function handleRedo() {
    if (!active?.current_version || redoStack.length === 0) return;
    const next = redoStack[redoStack.length - 1];
    if (!next) return;
    setUndoStack((u) => [...u, active.current_version!.content_json]);
    setRedoStack((r) => r.slice(0, -1));
    await savePatch(next);
  }

  async function handleTailor() {
    if (!active || !selectedJobId) return;
    setBusy("tailor");
    setStatusMsg(null);
    const res = await authFetch(tailorResumeUrl(active.id, true), {
      method: "POST",
      body: JSON.stringify({ job_id: selectedJobId }),
    });
    if (res.ok) {
      setTailorRun(await res.json());
      setStatusMsg("Tailoring suggestions ready for review.");
    } else {
      setStatusMsg("Tailoring failed. Check target job selection.");
    }
    setBusy(null);
  }

  async function handleSuggestionDecision(
    sugId: string,
    status: "accepted" | "rejected" | "edited",
    editedText?: string,
  ) {
    const res = await authFetch(patchSuggestionUrl(sugId), {
      method: "PATCH",
      body: JSON.stringify({ status, edited_text: editedText }),
    });
    if (res.ok && tailorRun) {
      const updated = await res.json();
      setTailorRun({
        ...tailorRun,
        suggestions: tailorRun.suggestions.map((s) => (s.id === sugId ? updated : s)),
      });
    }
  }

  async function handleApplyTailoring(approve = false) {
    if (!tailorRun) return;
    setBusy("apply");
    const res = await authFetch(applyTailoringRunUrl(tailorRun.id, approve), { method: "POST" });
    if (res.ok) {
      const updated = (await res.json()) as ResumeDetail;
      setActive(updated);
      await loadVersions(updated.id);
      setStatusMsg(approve ? "Applied & approved new version." : "Created new tailored draft version.");
    }
    setBusy(null);
  }

  async function handleAssess() {
    if (!active) return;
    setBusy("assess");
    const res = await authFetch(assessResumeUrl(active.id), {
      method: "POST",
      body: JSON.stringify({ job_id: selectedJobId || null }),
    });
    if (res.ok) setAssessment(await res.json());
    setBusy(null);
  }

  async function handleExport(format: "pdf" | "docx") {
    if (!active) return;
    setBusy(`export-${format}`);
    const res = await authFetch(exportResumeUrl(active.id), {
      method: "POST",
      body: JSON.stringify({ format }),
    });
    if (res.ok) {
      const art = (await res.json()) as DocumentArtifact;
      setArtifact(art);
      const dl = await authFetch(downloadArtifactUrl(art.id));
      if (dl.ok) {
        const blob = await dl.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `${active.title.toLowerCase().replace(/\s+/g, "-")}.${format}`;
        a.click();
        URL.revokeObjectURL(url);
      }
      setStatusMsg(`Exported ${format.toUpperCase()} (${art.size_bytes} bytes).`);
    } else {
      setStatusMsg(`Export ${format.toUpperCase()} failed (HTTP ${res.status}).`);
    }
    setBusy(null);
  }

  async function handleCoverLetter() {
    if (!active) return;
    setBusy("cover");
    const res = await authFetch(coverLettersUrl(), {
      method: "POST",
      body: JSON.stringify({
        title: `Cover Letter - ${active.title}`,
        job_id: selectedJobId || null,
        resume_id: active.id,
        tone: "professional",
      }),
    });
    if (res.ok) setCoverLetter(await res.json());
    setBusy(null);
  }

  async function handleSaveCoverLetter(approve = false) {
    if (!coverLetter) return;
    setBusy("cover-save");
    const res = await authFetch(coverLetterDetailUrl(coverLetter.id), {
      method: "PATCH",
      body: JSON.stringify({ body_text: coverLetter.body_text, approve }),
    });
    if (res.ok){setCoverLetter(await res.json());setLetterDirty(false)}
    setBusy(null);
  }

  async function handleExportCoverLetter() {
    if (!coverLetter) return;
    const res = await authFetch(exportCoverLetterUrl(coverLetter.id), { method: "POST" });
    if (res.ok) {
      const art = (await res.json()) as DocumentArtifact;
      const dl = await authFetch(downloadArtifactUrl(art.id));
      if (dl.ok) {
        const blob = await dl.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `cover-letter.${art.format}`;
        a.click();
        URL.revokeObjectURL(url);
      }
    }
  }

  const content = active?.current_version?.content_json;
  const basics = content?.basics ?? {};
  const summaryText = content?.summary?.content ?? "";
  const skillItems: { id: string; name: string }[] = content?.sections?.skills?.items ?? [];

  return (
    <div className="space-y-6">
<RequestNotice message={problem} dismiss={()=>setProblem("")}/>
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-border bg-card p-5">
        <div>
          <h1>Résumé studio</h1>
          <p className="text-sm text-muted-foreground">
            <Link className="underline" href={routes.profile}>Review your profile</Link> before importing. Approve a version and export it to use it in applications.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" size="sm" onClick={handleImportMaster} disabled={letterDirty||dirty||busy !== null}>
            {busy === "import" ? "Importing..." : "Import Master Resume"}
          </Button>
          <Button size="sm" onClick={handleCreateBlank} disabled={letterDirty||dirty||busy !== null}>
            + New Resume
          </Button>
        </div>
      </div>

      {statusMsg && (
        <div role="status" className="rounded-xl border border-border bg-secondary/40 px-4 py-2 text-xs text-foreground">
          {statusMsg}
        </div>
      )}

      {/* Resume Library */}
      {resumes.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {resumes.map((r) => (
            <button
              key={r.id}
              type="button"
              disabled={!!busy||dirty||letterDirty||active?.id===r.id} aria-pressed={active?.id===r.id} onClick={() => void selectResume(r.id)}
              className={`rounded-xl border px-3 py-1.5 text-xs font-medium transition ${
                active?.id === r.id
                  ? "border-primary bg-primary text-primary-foreground"
                  : "border-border bg-card text-foreground hover:bg-secondary/50"
              }`}
            >
              {r.title} {r.is_master ? "· Master" : ""}
            </button>
          ))}
        </div>
      )}

      {active && content ? (
        <div className="grid gap-6 lg:grid-cols-2">
          {/* Left: Structured Editor & Intelligence Controls */}
          <div className="space-y-5 rounded-2xl border border-border bg-card p-5">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-3">
              <div className="flex items-center gap-2">
                <Button variant="outline" size="sm" onClick={handleUndo} disabled={dirty||!!busy||undoStack.length === 0}>
                  Undo
                </Button>
                <Button variant="outline" size="sm" onClick={handleRedo} disabled={dirty||!!busy||redoStack.length === 0}>
                  Redo
                </Button>
                <Button
                  size="sm"
                  onClick={() => void savePatch(content)}
                  disabled={!!busy}
                >
                  {busy === "save" ? "Saving..." : "Save version"}
                </Button>
              </div>
              <div className="flex items-center gap-2">
                <Button variant="outline" size="sm" onClick={() => void handleExport("pdf")} disabled={dirty||busy !== null}>
                  Export PDF
                </Button>
                <Button variant="outline" size="sm" onClick={() => void handleExport("docx")} disabled={dirty||busy !== null}>
                  Export DOCX
                </Button>
              </div>
            </div>

            <fieldset className="min-w-0 space-y-4" disabled={!!busy}>
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="space-y-1 text-xs font-medium text-muted-foreground">
                Template
                <select
                  className="w-full rounded-lg border border-border bg-background px-2.5 py-1.5 text-sm text-foreground"
                  value={active.template_id}
                  onChange={(e) => void savePatch(content, { template_id: e.target.value })}
                >
                  {templates.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.name}
                    </option>
                  ))}
                </select>
              </label>
              <div className="space-y-1 text-xs font-medium text-muted-foreground">
                Locked sections (protected from AI)
                <div className="flex flex-wrap gap-1.5 pt-1">
                  {["education", "experience", "summary", "skills"].map((sec) => {
                    const locked = active.locked_sections.includes(sec);
                    return (
                      <button
                        key={sec}
                        type="button"
                        onClick={() => {
                          const next = locked
                            ? active.locked_sections.filter((x) => x !== sec)
                            : [...active.locked_sections, sec];
                          void savePatch(content, { locked_sections: next });
                        }}
                        className={`rounded-md border px-2 py-0.5 text-xs ${
                          locked ? "border-primary bg-primary/15 text-foreground" : "border-border text-muted-foreground"
                        }`}
                      >
                        {locked ? "🔒 " : ""}
                        {sec}
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>

            {/* Typography, Spacing & Section Order */}
            <div className="grid gap-3 rounded-xl border border-border bg-background/50 p-3 text-xs sm:grid-cols-4">
              <label className="space-y-1 text-muted-foreground">
                Font size (pt)
                <input
                  type="number"
                  min={8}
                  max={14}
                  className="w-full rounded border border-border bg-background px-2 py-1 text-foreground"
                  value={content?.metadata?.typography?.body?.fontSize ?? 10}
                  onChange={(e) =>
                    mutateContent((d) => {
                      d.metadata = d.metadata ?? {};
                      d.metadata.typography = d.metadata.typography ?? { body: {}, heading: {} };
                      d.metadata.typography.body = {
                        ...d.metadata.typography.body,
                        fontSize: Number(e.target.value) || 10,
                      };
                    })
                  }
                />
              </label>
              <label className="space-y-1 text-muted-foreground">
                Line height
                <input
                  type="number"
                  step={0.1}
                  min={1.1}
                  max={2.0}
                  className="w-full rounded border border-border bg-background px-2 py-1 text-foreground"
                  value={content?.metadata?.typography?.body?.lineHeight ?? 1.5}
                  onChange={(e) =>
                    mutateContent((d) => {
                      d.metadata = d.metadata ?? {};
                      d.metadata.typography = d.metadata.typography ?? { body: {}, heading: {} };
                      d.metadata.typography.body = {
                        ...d.metadata.typography.body,
                        lineHeight: Number(e.target.value) || 1.5,
                      };
                    })
                  }
                />
              </label>
              <label className="space-y-1 text-muted-foreground">
                Margin X (mm)
                <input
                  type="number"
                  min={6}
                  max={28}
                  className="w-full rounded border border-border bg-background px-2 py-1 text-foreground"
                  value={content?.metadata?.page?.marginX ?? 14}
                  onChange={(e) =>
                    mutateContent((d) => {
                      d.metadata = d.metadata ?? {};
                      d.metadata.page = { ...d.metadata.page, marginX: Number(e.target.value) || 14 };
                    })
                  }
                />
              </label>
              <label className="space-y-1 text-muted-foreground">
                Margin Y (mm)
                <input
                  type="number"
                  min={6}
                  max={28}
                  className="w-full rounded border border-border bg-background px-2 py-1 text-foreground"
                  value={content?.metadata?.page?.marginY ?? 12}
                  onChange={(e) =>
                    mutateContent((d) => {
                      d.metadata = d.metadata ?? {};
                      d.metadata.page = { ...d.metadata.page, marginY: Number(e.target.value) || 12 };
                    })
                  }
                />
              </label>
              <div className="col-span-full flex flex-wrap items-center gap-1.5 pt-1">
                <span className="font-medium text-muted-foreground">Section order:</span>
                {((content?.metadata?.layout?.pages?.[0]?.main as string[]) ?? [
                  "summary",
                  "experience",
                  "education",
                  "projects",
                ]).map((sec, idx, arr) => (
                  <button
                    key={sec}
                    type="button"
                    disabled={idx === 0}
                    onClick={() =>
                      mutateContent((d) => {
                        const page = d.metadata?.layout?.pages?.[0];
                        if (!page?.main || idx === 0) return;
                        const copy = [...page.main];
                        [copy[idx - 1], copy[idx]] = [copy[idx], copy[idx - 1]];
                        page.main = copy;
                      })
                    }
                    className="rounded border border-border px-2 py-0.5 text-[11px] hover:bg-secondary/50 disabled:opacity-50"
                    title="Move section earlier"
                  >
                    {idx > 0 ? "← " : ""}
                    {sec}
                  </button>
                ))}
              </div>
            </div>

            {/* Basics */}
            <div className="grid gap-3 sm:grid-cols-2">
              <input
                aria-label="Full name"
                className="rounded-lg border border-border bg-background px-3 py-1.5 text-sm"
                placeholder="Full name"
                value={basics.name ?? ""}
                onChange={(e) =>
                  mutateContent((d) => {
                    d.basics = { ...d.basics, name: e.target.value };
                  })
                }
              />
              <input
                aria-label="Headline"
                className="rounded-lg border border-border bg-background px-3 py-1.5 text-sm"
                placeholder="Target headline"
                value={basics.headline ?? ""}
                onChange={(e) =>
                  mutateContent((d) => {
                    d.basics = { ...d.basics, headline: e.target.value };
                  })
                }
              />
            </div>

            {/* Summary */}
            <label className="block space-y-1 text-xs font-medium text-muted-foreground">
              Professional summary
              <textarea
                rows={4}
                className="w-full rounded-lg border border-border bg-background p-2.5 text-sm text-foreground"
                value={summaryText}
                onChange={(e) =>
                  mutateContent((d) => {
                    d.summary = { ...d.summary, content: e.target.value };
                  })
                }
              />
            </label>

            </fieldset>{selectedJobId&&!dirty&&!letterDirty&&<Link className="text-sm font-medium underline" href={workspaceLink("applications",{job:selectedJobId,resume:active.id})}>Continue to application preparation →</Link>}
            <div className="space-y-3 rounded-xl border border-border bg-background/60 p-3.5">
              <div className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                AI Tailoring &amp; ATS Alignment
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <select
                  aria-label="Target job"
                  className="min-w-[200px] flex-1 rounded-lg border border-border bg-background px-2.5 py-1.5 text-xs"
                  value={selectedJobId}
                  disabled={!!busy||letterDirty} onChange={(e)=>{setSelectedJobId(e.target.value);setTailorRun(null);setAssessment(null);setCoverLetter(null)}}
                >
                  <option value="">Select a recommended job...</option>
                  {jobs.map((j) => (
                    <option key={j.job_id} value={j.job_id}>
                      {j.title} — {j.company_name}
                    </option>
                  ))}
                </select>
                <Button size="sm" onClick={handleTailor} disabled={dirty||!selectedJobId || busy !== null}>
                  {busy === "tailor" ? "Tailoring..." : "Tailor Resume"}
                </Button>
                <Button variant="outline" size="sm" onClick={handleAssess} disabled={dirty||busy !== null}>
                  Run ATS Check
                </Button>
                <Button variant="outline" size="sm" onClick={handleCoverLetter} disabled={letterDirty||dirty||busy !== null}>
                  Cover Letter
                </Button>
              </div>
            </div>

            {/* Tailoring Suggestions */}
            {tailorRun && !dirty && (
              <div className="space-y-3 rounded-xl border border-border p-3.5">
                <div className="flex flex-wrap gap-2 items-center justify-between">
                  <span className="text-xs font-semibold text-foreground">
                    Tailoring Suggestions ({tailorRun.suggestions.length})
                  </span>
                  <div className="flex flex-wrap gap-2">
                    <Button size="sm" variant="outline" onClick={() => void handleApplyTailoring(false)}>
                      Apply as Draft
                    </Button>
                    <Button size="sm" onClick={() => void handleApplyTailoring(true)}>
                      Apply &amp; Approve
                    </Button>
                  </div>
                </div>
                {tailorRun.suggestions.map((s) => (
                  <div key={s.id} className="space-y-2 rounded-lg border border-border bg-background p-3 text-xs">
                    <div className="flex flex-wrap gap-2 items-center justify-between">
                      <span className="font-semibold uppercase text-foreground">{s.section_key}</span>
                      <span className="rounded bg-secondary px-2 py-0.5 text-[11px]">{s.status}</span>
                    </div>
                    {s.before_text && (
                      <p className="text-muted-foreground line-through">{s.before_text}</p>
                    )}
                    <p className="font-medium text-foreground">{s.edited_text || s.after_text}</p>
                    <p className="text-muted-foreground">
                      {s.rationale} · Evidence: {s.evidence_refs.join(", ")}
                    </p>
                    <div className="flex flex-wrap gap-2">
                      <Button size="sm" variant="outline" onClick={() => void handleSuggestionDecision(s.id, "accepted")}>
                        Accept
                      </Button>
                      <Button size="sm" variant="ghost" onClick={() => void handleSuggestionDecision(s.id, "rejected")}>
                        Reject
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            )}

            {/* ATS Assessment Breakdown */}
            {assessment && (
              <div className="space-y-2 rounded-xl border border-border p-3.5 text-xs">
                <div className="flex flex-wrap gap-2 items-center justify-between font-semibold text-foreground">
                  <span>ATS Content Alignment (Internal Estimate)</span>
                  <span>{Math.round(assessment.overall_alignment * 100)}%</span>
                </div>
                <div className="grid grid-cols-2 gap-2 text-muted-foreground">
                  <div>Keywords: {assessment.keyword_coverage !== null ? `${Math.round(assessment.keyword_coverage * 100)}%` : "N/A"}</div>
                  <div>Skills: {assessment.skills_coverage !== null ? `${Math.round(assessment.skills_coverage * 100)}%` : "N/A"}</div>
                  <div>Title match: {assessment.title_match !== null ? `${Math.round(assessment.title_match * 100)}%` : "N/A"}</div>
                  <div>Completeness: {Math.round((assessment.section_completeness ?? 0) * 100)}%</div>
                </div>
                {assessment.missing_keywords.length > 0 && (
                  <p className="text-muted-foreground">
                    Missing JD skills: {assessment.missing_keywords.join(", ")}
                  </p>
                )}
              </div>
            )}
          </div>

          {/* Right: Live Document Preview, Version History & Cover Letter */}
          <div className="space-y-5">
            <div className="rounded-2xl border border-border bg-white p-8 text-neutral-900 shadow-sm">
              <div className="border-b border-neutral-200 pb-4">
                <h3 className="text-2xl font-bold tracking-tight">{basics.name || "Your Name"}</h3>
                <p className="text-sm text-neutral-600">{basics.headline || "Target Role"}</p>
                <p className="mt-1 text-xs text-neutral-500">{basics.email}</p>
              </div>
              {summaryText && (
                <div className="mt-4">
                  <h4 className="text-xs font-bold uppercase tracking-wider text-neutral-500">Summary</h4>
                  <p className="mt-1 text-sm leading-relaxed text-neutral-800">{summaryText}</p>
                </div>
              )}
              {skillItems.length > 0 && (
                <div className="mt-4">
                  <h4 className="text-xs font-bold uppercase tracking-wider text-neutral-500">Skills</h4>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {skillItems.map((sk) => (
                      <span key={sk.id} className="rounded bg-neutral-100 px-2 py-0.5 text-xs text-neutral-800">
                        {sk.name}
                      </span>
                    ))}
                  </div>
                </div>
              )}
              {(content?.sections?.experience?.items ?? []).length > 0 && (
                <div className="mt-4">
                  <h4 className="text-xs font-bold uppercase tracking-wider text-neutral-500">Experience</h4>
                  <div className="mt-2 space-y-2">
                    {(content.sections.experience.items as any[]).map((exp) => (
                      <div key={exp.id} className="text-xs">
                        <div className="font-semibold">{exp.position} · {exp.company}</div>
                        <p className="mt-0.5 whitespace-pre-line text-neutral-700">{exp.description}</p>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {artifact && (
              <div className="rounded-xl border border-border bg-card p-3 text-xs text-muted-foreground">
                Last export: {artifact.format.toUpperCase()} · {artifact.size_bytes} bytes · SHA256{" "}
                <code>{artifact.sha256_digest.slice(0, 12)}...</code>
              </div>
            )}

            {/* Version History */}
            <div className="rounded-2xl border border-border bg-card p-4">
              <h4 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                Version History ({versions.length})
              </h4>
              <div className="mt-2 max-h-80 space-y-2 overflow-auto">
                {versions.map((v) => (
                  <div key={v.id} className="flex flex-wrap gap-2 items-center justify-between text-xs">
                    <span>
                      v{v.version_number} ({v.template_id}) {v.is_approved ? "✅ Approved" : "Draft"}
                    </span>
                    <div className="flex flex-wrap gap-2">
                      {!v.is_approved && (
                        <button
                          type="button"
                          className="underline" disabled={dirty||!!busy||letterDirty}
                          onClick={async () => {
                            const r = await authFetch(approveVersionUrl(active.id, v.id), { method: "POST" });
                            if (r.ok) await loadVersions(active.id);
                          }}
                        >
                          Approve
                        </button>
                      )}
                      {v.id !== active.current_version_id && (
                        <button
                          type="button"
                          className="underline" disabled={dirty||!!busy||letterDirty}
                          onClick={async () => {
                            const r = await authFetch(restoreVersionUrl(active.id, v.id), { method: "POST" });
                            if (r.ok){switchDocument(await r.json());await loadVersions(active.id)}
                          }}
                        >
                          Restore
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* Cover Letter Editor */}
            {coverLetter && (
              <div className="space-y-3 rounded-2xl border border-border bg-card p-4">
                <div className="flex flex-wrap gap-2 items-center justify-between">
                  <h4 className="text-sm font-semibold">{coverLetter.title}</h4>
                  <span className="text-xs text-muted-foreground">
                    v{coverLetter.version_number} {coverLetter.is_approved ? "✅ Approved" : ""}
                  </span>
                </div>
                <textarea
                  rows={8} aria-label="Cover letter" disabled={!!busy}
                  className="w-full rounded-lg border border-border bg-background p-2.5 text-xs"
                  value={coverLetter.body_text}
                  onChange={(e) => {setLetterDirty(true);setCoverLetter({ ...coverLetter, is_approved:false, body_text: e.target.value })}}
                />
                <div className="flex flex-wrap gap-2">
                  <Button size="sm" variant="outline" onClick={() => void handleSaveCoverLetter(false)}>
                    Save Draft
                  </Button>
                  <Button size="sm" onClick={() => void handleSaveCoverLetter(true)}>
                    Approve Letter
                  </Button>
                  <Button size="sm" variant="outline" disabled={letterDirty||!!busy} onClick={handleExportCoverLetter}>
                    Export PDF
                  </Button>
                </div>
              </div>
            )}
          </div>
        </div>
      ) : (
        <div className="rounded-2xl border border-dashed border-border p-10 text-center text-sm text-muted-foreground">
          {loading?"Loading library…":problem?"Library unavailable.":<>No résumés yet. Click <strong>Import Master Resume</strong> to build one from your parsed résumé and verified evidence, or click <strong>+ New Resume</strong>.</>}
        </div>
      )}
    </div>
  );
}
