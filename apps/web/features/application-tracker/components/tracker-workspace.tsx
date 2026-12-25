"use client";

import Link from "next/link";
import { trackerLink } from "@/config/workspaces";
import { useSearchParams } from "next/navigation";
import { changeQuery } from "@/lib/use-workspace-state";
import { useRef } from "react";
import { useWorkspaceApi } from "@/lib/use-workspace-api";
import { RequestNotice } from "@/components/request-notice";
import {
  DndContext,
  DragEndEvent,
  PointerSensor,
  useDraggable,
  useDroppable,
  useSensor,
  useSensors,
} from "@dnd-kit/core";
import {
  ColumnDef,
  flexRender,
  getCoreRowModel,
  getSortedRowModel,
  SortingState,
  useReactTable,
} from "@tanstack/react-table";
import {
  AlertTriangle,
  Calendar,
  ExternalLink,
  Kanban,
  Plus,
  Search,
  Table2,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  trackerCreateUrl,
  trackerListUrl,
  trackerTransitionUrl,
} from "../api/client";

export const RECRUITMENT_STAGES = [
  "APPLIED",
  "UNDER_REVIEW",
  "SHORTLISTED",
  "ASSESSMENT",
  "INTERVIEW",
  "OFFER",
  "ACCEPTED",
  "DECLINED",
  "REJECTED",
  "WITHDRAWN",
  "CLOSED",
] as const;

export type TrackedApp = {
  id: string;
  application_id: string | null;
  provenance: string;
  company_name: string;
  job_title: string;
  location: string;
  source_url: string;
  source_name: string;
  outcome_stage: string;
  applied_at: string;
  last_activity_at: string;
  version_lock: number;
  is_uncertain_submission: boolean;
  upcoming_interview_count: number;
  pending_assessment_count: number;
  needs_attention: boolean;
};

function KanbanCard({
  item,
  onStageChange,
  onPreview,
}: {
  item: TrackedApp;
  onStageChange: (item: TrackedApp, toStage: string) => void;
  onPreview: (item: TrackedApp) => void;
}) {
  const { attributes, listeners, setNodeRef, transform, isDragging } =
    useDraggable({
      id: item.id,
      data: { item },
    });

  const style = transform
    ? { transform: `translate3d(${transform.x}px, ${transform.y}px, 0)` }
    : undefined;

  return (
    <div
      ref={setNodeRef}
      style={style}
      className={`rounded-xl border border-border bg-card p-3 text-xs shadow-xs transition ${
        isDragging ? "opacity-60 ring-2 ring-primary" : ""
      }`}
    >
      <div className="flex items-start justify-between gap-2">
        <div
          {...listeners}
          {...attributes}
          className="cursor-grab font-semibold text-foreground"
        >
          {item.company_name}
        </div>
        {item.is_uncertain_submission && (
          <span
            title="Unconfirmed submission — verify completion"
            className="inline-flex items-center gap-0.5 rounded bg-amber-500/15 px-1.5 py-0.5 text-[10px] font-medium text-amber-800"
          >
            <AlertTriangle className="h-3 w-3" /> Uncertain
          </span>
        )}
      </div>
      <div className="mt-0.5 font-medium text-foreground/90">
        {item.job_title}
      </div>
      <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-muted-foreground">
        <span>{item.source_name}</span>
        {item.upcoming_interview_count > 0 && (
          <span className="inline-flex items-center gap-0.5 rounded bg-primary/10 px-1.5 py-0.5 text-primary">
            <Calendar className="h-3 w-3" /> {item.upcoming_interview_count}{" "}
            interview
          </span>
        )}
      </div>
      <div className="mt-2.5 flex items-center justify-between gap-2 border-t border-border pt-2">
        <select
          aria-label={`Move ${item.job_title} stage`}
          value={item.outcome_stage}
          onChange={(e) => onStageChange(item, e.target.value)}
          className="ws-compact"
        >
          {RECRUITMENT_STAGES.map((st) => (
            <option key={st} value={st}>
              {st.replaceAll("_", " ")}
            </option>
          ))}
        </select>
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => onPreview(item)}
            className="text-[11px] font-medium text-primary hover:underline"
          >
            Preview
          </button>
          <Link
            href={trackerLink(item.id)}
            className="text-[11px] font-medium text-foreground underline"
          >
            Open
          </Link>
        </div>
      </div>
    </div>
  );
}

function KanbanColumn({
  stage,
  items,
  onStageChange,
  onPreview,
}: {
  stage: string;
  items: TrackedApp[];
  onStageChange: (item: TrackedApp, toStage: string) => void;
  onPreview: (item: TrackedApp) => void;
}) {
  const { setNodeRef, isOver } = useDroppable({ id: stage });
  return (
    <div
      ref={setNodeRef}
      className={`flex w-72 shrink-0 flex-col rounded-2xl border border-border bg-background/60 p-3 ${
        isOver ? "ring-2 ring-primary/50" : ""
      }`}
    >
      <div className="mb-3 flex items-center justify-between">
        <span className="text-xs font-semibold uppercase tracking-wide text-foreground">
          {stage.replaceAll("_", " ")}
        </span>
        <span className="rounded-full bg-secondary px-2 py-0.5 text-[11px] font-medium">
          {items.length}
        </span>
      </div>
      <div className="space-y-2.5">
        {items.map((item) => (
          <KanbanCard
            key={item.id}
            item={item}
            onStageChange={onStageChange}
            onPreview={onPreview}
          />
        ))}
      </div>
    </div>
  );
}

export function TrackerWorkspace() {
  const { authFetch, problem, setProblem } = useWorkspaceApi();
  const [items, setItems] = useState<TrackedApp[]>([]);
  const params = useSearchParams();
  const view = params.get("view") === "table" ? "table" : "kanban";
  const application = params.get("application");
  const query = params.get("q") ?? "";
  const stage = RECRUITMENT_STAGES.find((s) => s === params.get("stage")) ?? "";
  const [loading, setLoading] = useState(true);
  const latest = useRef(0);
  const [sorting, setSorting] = useState<SortingState>([]);
  const [preview, setPreview] = useState<TrackedApp | null>(null);
  const [showAdd, setShowAdd] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");
  const [extCompany, setExtCompany] = useState("");
  const [extTitle, setExtTitle] = useState("");
  const [extUrl, setExtUrl] = useState("");
  const [extNotes, setExtNotes] = useState("");

  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 6 } }),
  );

  const loadAll = useCallback(async () => {
    const key = ++latest.current;
    setLoading(true);
    setProblem("");
    const res = await authFetch(
      trackerListUrl({ stage, q: query || undefined }),
    );
    if (res.ok) {
      const data = await res.json();
      if (key === latest.current)
        setItems(
          (data.items ?? []).filter(
            (item: TrackedApp) =>
              !application || item.application_id === application,
          ),
        );
    }
    if (key === latest.current) setLoading(false);
  }, [authFetch, query, stage, setProblem, application]);

  useEffect(() => {
    const timer = setTimeout(() => void loadAll(), 250);
    return () => {
      clearTimeout(timer);
      latest.current++;
    };
  }, [loadAll]);

  async function handleStageChange(item: TrackedApp, toStage: string) {
    if (item.outcome_stage === toStage) return;
    const prevItems = items;
    setItems((cur) =>
      cur.map((x) => (x.id === item.id ? { ...x, outcome_stage: toStage } : x)),
    );
    const res = await authFetch(trackerTransitionUrl(item.id), {
      method: "POST",
      body: JSON.stringify({
        to_stage: toStage,
        expected_version: item.version_lock,
      }),
    });
    if (!res.ok) {
      setItems(prevItems);
      setStatusMsg("Stage update failed or conflicted; rolled back.");
      return;
    }
    const updated = (await res.json()) as TrackedApp;
    setItems((cur) => cur.map((x) => (x.id === item.id ? updated : x)));
    if (stage) await loadAll();
    setStatusMsg(
      `Moved ${item.company_name} — ${item.job_title} to ${toStage}.`,
    );
  }

  function onDragEnd(event: DragEndEvent) {
    const item = event.active.data.current?.item as TrackedApp | undefined;
    const overStage = event.over?.id ? String(event.over.id) : "";
    if (
      item &&
      overStage &&
      RECRUITMENT_STAGES.includes(
        overStage as (typeof RECRUITMENT_STAGES)[number],
      )
    ) {
      void handleStageChange(item, overStage);
    }
  }

  async function handleCreateExternal(e: React.FormEvent) {
    e.preventDefault();
    const res = await authFetch(trackerCreateUrl(), {
      method: "POST",
      body: JSON.stringify({
        company_name: extCompany,
        job_title: extTitle,
        source_url: extUrl,
        notes: extNotes,
      }),
    });
    if (res.ok) {
      setShowAdd(false);
      setExtCompany("");
      setExtTitle("");
      setExtUrl("");
      setExtNotes("");
      setStatusMsg("External application added to tracker.");
      await loadAll();
    } else {
      const err = await res.json().catch(() => ({}));
      setStatusMsg(
        err?.error?.message ?? "Could not add external application.",
      );
    }
  }

  const columns = useMemo<ColumnDef<TrackedApp>[]>(
    () => [
      { accessorKey: "company_name", header: "Employer" },
      { accessorKey: "job_title", header: "Role" },
      { accessorKey: "outcome_stage", header: "Stage" },
      { accessorKey: "source_name", header: "Source" },
      {
        accessorKey: "applied_at",
        header: "Applied",
        cell: ({ getValue }) =>
          new Date(String(getValue())).toLocaleDateString(),
      },
      {
        id: "actions",
        header: "Details",
        cell: ({ row }) => (
          <Link
            href={trackerLink(row.original.id)}
            className="text-primary underline"
          >
            Open
          </Link>
        ),
      },
    ],
    [],
  );

  const table = useReactTable({
    data: items,
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  });

  const visibleStages = RECRUITMENT_STAGES.filter((s) => !stage || s === stage);

  return (
    <div className="space-y-6">
      <RequestNotice message={problem} dismiss={() => setProblem("")} />
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-border pb-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-primary">
            Application Tracker
          </p>
          <h1 className="mt-1 font-display text-3xl text-foreground">
            Recruitment Pipeline
          </h1>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Filter by recruitment stage"
            className="ws-field"
            value={stage}
            onChange={(e) => changeQuery({ stage: e.target.value })}
          >
            <option value="">All stages</option>
            {RECRUITMENT_STAGES.map((s) => (
              <option key={s} value={s}>
                {s.replaceAll("_", " ")}
              </option>
            ))}
          </select>
          <div className="relative">
            <Search className="absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted-foreground" />
            <input
              aria-label="Search tracked applications"
              placeholder="Filter employer or role..."
              value={query}
              onChange={(e) => changeQuery({ q: e.target.value }, true)}
              className="rounded-lg border border-border bg-card py-1.5 pl-8 pr-3 text-xs"
            />
          </div>
          <Button
            size="sm"
            variant={view === "kanban" ? "default" : "outline"}
            onClick={() => changeQuery({ view: "kanban" })}
          >
            <Kanban className="mr-1.5 h-3.5 w-3.5" /> Kanban
          </Button>
          <Button
            size="sm"
            variant={view === "table" ? "default" : "outline"}
            onClick={() => changeQuery({ view: "table" })}
          >
            <Table2 className="mr-1.5 h-3.5 w-3.5" /> Table
          </Button>
          <Button size="sm" onClick={() => setShowAdd((v) => !v)}>
            <Plus className="mr-1.5 h-3.5 w-3.5" /> Track External
          </Button>
        </div>
      </div>

      {statusMsg && (
        <div className="rounded-xl border border-primary/30 bg-primary/5 px-4 py-2.5 text-xs">
          {statusMsg}
        </div>
      )}

      {showAdd && (
        <form
          onSubmit={handleCreateExternal}
          className="grid gap-3 rounded-2xl border border-border bg-card p-5 md:grid-cols-2"
        >
          <input
            required
            aria-label="Employer name"
            placeholder="Employer name *"
            value={extCompany}
            onChange={(e) => setExtCompany(e.target.value)}
            className="rounded-lg border border-border bg-background px-3 py-2 text-xs"
          />
          <input
            required
            aria-label="Job title"
            placeholder="Job title *"
            value={extTitle}
            onChange={(e) => setExtTitle(e.target.value)}
            className="rounded-lg border border-border bg-background px-3 py-2 text-xs"
          />
          <input
            aria-label="Original job URL"
            placeholder="Original job URL (optional)"
            value={extUrl}
            onChange={(e) => setExtUrl(e.target.value)}
            className="rounded-lg border border-border bg-background px-3 py-2 text-xs"
          />
          <input
            aria-label="Initial notes"
            placeholder="Initial notes (optional)"
            value={extNotes}
            onChange={(e) => setExtNotes(e.target.value)}
            className="rounded-lg border border-border bg-background px-3 py-2 text-xs"
          />
          <div className="flex gap-2 md:col-span-2">
            <Button size="sm" type="submit">
              Save External Application
            </Button>
            <Button
              size="sm"
              type="button"
              variant="outline"
              onClick={() => setShowAdd(false)}
            >
              Cancel
            </Button>
          </div>
        </form>
      )}

      {application && (
        <button
          className="text-sm underline"
          onClick={() => changeQuery({ application: "" })}
        >
          Clear application filter
        </button>
      )}
      {loading ? (
        <p role="status">Loading pipeline…</p>
      ) : !items.length && !problem ? (
        <p className="ws-panel text-sm">
          {application || query || stage
            ? "No applications match these filters."
            : "Track an external application or submit an approved application to start your pipeline."}
        </p>
      ) : null}
      {view === "kanban" ? (
        <DndContext sensors={sensors} onDragEnd={onDragEnd}>
          <div
            role="region"
            aria-label="Pipeline stages"
            tabIndex={0}
            className="flex gap-4 overflow-x-auto pb-4"
          >
            {visibleStages.map((stage) => (
              <KanbanColumn
                key={stage}
                stage={stage}
                items={items.filter((i) => i.outcome_stage === stage)}
                onStageChange={handleStageChange}
                onPreview={setPreview}
              />
            ))}
          </div>
        </DndContext>
      ) : (
        <div className="overflow-x-auto rounded-2xl border border-border bg-card">
          <table className="w-full min-w-[40rem] text-left text-xs">
            <thead className="border-b border-border bg-secondary/40">
              {table.getHeaderGroups().map((hg) => (
                <tr key={hg.id}>
                  {hg.headers.map((h) => (
                    <th
                      key={h.id}
                      aria-sort={
                        h.column.getIsSorted() === "asc"
                          ? "ascending"
                          : h.column.getIsSorted() === "desc"
                            ? "descending"
                            : undefined
                      }
                      className="cursor-pointer px-4 py-3 font-semibold"
                    >
                      {h.column.getCanSort() ? (
                        <button onClick={h.column.getToggleSortingHandler()}>
                          {flexRender(
                            h.column.columnDef.header,
                            h.getContext(),
                          )}{" "}
                          {h.column.getIsSorted() === "asc"
                            ? "↑"
                            : h.column.getIsSorted() === "desc"
                              ? "↓"
                              : "↕"}
                        </button>
                      ) : (
                        flexRender(h.column.columnDef.header, h.getContext())
                      )}
                    </th>
                  ))}
                </tr>
              ))}
            </thead>
            <tbody className="divide-y divide-border">
              {table.getRowModel().rows.map((r) => (
                <tr key={r.id} className="hover:bg-secondary/20">
                  {r.getVisibleCells().map((c) => (
                    <td key={c.id} className="px-4 py-3">
                      {flexRender(c.column.columnDef.cell, c.getContext())}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {preview && (
        <div className="rounded-2xl border border-border bg-card p-5 text-xs space-y-2">
          <div className="flex items-center justify-between">
            <h3 className="font-display text-lg text-foreground">
              {preview.company_name} — {preview.job_title}
            </h3>
            <Button
              size="sm"
              variant="outline"
              onClick={() => setPreview(null)}
            >
              Close
            </Button>
          </div>
          <p className="text-muted-foreground">
            Stage: <strong>{preview.outcome_stage}</strong> · Provenance:{" "}
            {preview.provenance}
          </p>
          <div className="flex gap-3 pt-1">
            <Link
              href={trackerLink(preview.id)}
              className="font-medium text-primary underline"
            >
              Open full workspace
            </Link>
            {preview.source_url && (
              <a
                href={preview.source_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 underline"
              >
                Job Posting <ExternalLink className="h-3 w-3" />
              </a>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
