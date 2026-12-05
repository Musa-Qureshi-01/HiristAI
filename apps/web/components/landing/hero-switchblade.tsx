"use client";

import { useState } from "react";
import {
  ArrowUp,
  Compass,
  FileCheck2,
  GitCompare,
  MapPin,
  Search,
  ShieldCheck,
} from "lucide-react";
import { switchbladeTabs } from "@/content/landing";
import { cn } from "@/lib/utils";

const QUICK_CHIPS = [
  { label: "Discover", icon: Search, query: "Senior Python Engineer · India or Remote" },
  { label: "Verify", icon: ShieldCheck, query: "Check stale-listing & reposting signals" },
  { label: "Skills", icon: FileCheck2, query: "Extract FastAPI, PostgreSQL & Docker requirements" },
  { label: "Remote", icon: MapPin, query: "Verified remote roles in Europe & APAC" },
  { label: "Compare", icon: GitCompare, query: "Compare Greenhouse vs Lever direct postings" },
] as const;

export function HeroSwitchblade() {
  const [activeId, setActiveId] = useState<string>(switchbladeTabs[0].id);
  const [activeChip, setActiveChip] = useState<string | null>(null);
  const current = switchbladeTabs.find((t) => t.id === activeId) ?? switchbladeTabs[0];

  const displayedQuery =
    QUICK_CHIPS.find((c) => c.label === activeChip)?.query ?? current.query;

  return (
    <div className="relative mx-auto flex min-h-[380px] md:min-h-[440px] w-full flex-col items-center justify-between overflow-hidden rounded-[var(--radius-xl)] md:rounded-[var(--hero-media-radius)] hero-switchblade-backdrop px-5 py-10 sm:px-10 md:py-14 shadow-[var(--shadow-sm)]">
      <div className="h-2" aria-hidden="true" />

      <div className="w-full max-w-2xl space-y-5 text-center">
        <div className="flex items-center justify-between gap-3 rounded-2xl bg-surface px-4 py-3.5 shadow-[var(--shadow-md)]">
          <div className="flex items-center gap-3 text-left text-[15px] text-foreground">
            <Compass className="size-4 text-muted-foreground shrink-0" aria-hidden="true" />
            <span className="truncate font-normal">{displayedQuery}</span>
          </div>
          <a
            href={`/jobs?q=${encodeURIComponent(displayedQuery)}`}
            aria-label="Search verified jobs"
            className="inline-flex size-9 shrink-0 items-center justify-center rounded-xl bg-primary/15 text-primary transition-colors hover:bg-primary hover:text-primary-foreground"
          >
            <ArrowUp className="size-4" aria-hidden="true" />
          </a>
        </div>

        <div className="flex flex-wrap items-center justify-center gap-2">
          {QUICK_CHIPS.map((chip) => {
            const Icon = chip.icon;
            const selected = activeChip === chip.label;
            return (
              <button
                key={chip.label}
                type="button"
                onClick={() => setActiveChip(selected ? null : chip.label)}
                className={cn(
                  "inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-medium shadow-[var(--shadow-xs)] transition-all",
                  selected
                    ? "bg-primary text-primary-foreground"
                    : "bg-surface/95 text-foreground hover:bg-surface",
                )}
              >
                <Icon className="size-3.5 opacity-75" aria-hidden="true" />
                {chip.label}
              </button>
            );
          })}
        </div>
      </div>

      <div className="mt-8 flex justify-center">
        <div
          role="tablist"
          aria-label="HiristAI product capabilities"
          className="inline-flex flex-wrap items-center justify-center gap-1 rounded-2xl bg-surface/95 p-1.5 shadow-[var(--shadow-md)]"
        >
          {switchbladeTabs.map((tab) => {
            const active = tab.id === current.id;
            return (
              <button
                key={tab.id}
                role="tab"
                type="button"
                aria-selected={active}
                onClick={() => {
                  setActiveId(tab.id);
                  setActiveChip(null);
                }}
                className={cn(
                  "rounded-xl px-4 py-2 text-sm font-medium transition-colors",
                  active
                    ? "bg-primary text-primary-foreground"
                    : "text-muted-foreground hover:text-foreground",
                )}
              >
                {tab.label}
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}
