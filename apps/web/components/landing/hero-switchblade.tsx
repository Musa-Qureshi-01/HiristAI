"use client";

import { useState } from "react";
import { ArrowUpRight, Search } from "lucide-react";
import { switchbladeTabs } from "@/content/landing";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

export function HeroSwitchblade() {
  const [activeId, setActiveId] = useState<string>(switchbladeTabs[0].id);
  const current = switchbladeTabs.find((t) => t.id === activeId) ?? switchbladeTabs[0];

  return (
    <div className="relative mx-auto w-full overflow-hidden rounded-[var(--radius-xl)] md:rounded-[var(--hero-media-radius)] hero-switchblade-backdrop p-5 sm:p-8 md:p-12 shadow-[var(--shadow-sm)]">
      <div className="mx-auto max-w-3xl space-y-4">
        <div className="flex items-center justify-between gap-3 rounded-2xl border border-border bg-surface px-4 py-3.5 shadow-[var(--shadow-sm)]">
          <div className="flex items-center gap-3 text-sm text-foreground">
            <Search className="size-4 text-muted-foreground shrink-0" aria-hidden="true" />
            <span className="font-medium">{current.query}</span>
          </div>
          <Badge variant="accent">{current.badge}</Badge>
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          {current.items.map((item) => (
            <div
              key={item.role}
              className="rounded-2xl border border-border bg-surface/95 p-4 shadow-[var(--shadow-xs)]"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="font-semibold text-foreground">{item.role}</p>
                  <p className="text-xs text-muted-foreground mt-0.5">{item.company}</p>
                </div>
                <ArrowUpRight className="size-4 text-muted-foreground shrink-0" aria-hidden="true" />
              </div>
              <p className="mt-2 text-xs text-muted-foreground">{item.meta}</p>
              <div className="mt-3 flex flex-wrap gap-1.5">
                {item.skills.map((skill) => (
                  <Badge key={skill} variant="outline">
                    {skill}
                  </Badge>
                ))}
              </div>
              {item.risk && (
                <p className="mt-3 rounded-lg bg-warning-bg px-2.5 py-1.5 text-xs text-warning">
                  {item.risk}
                </p>
              )}
            </div>
          ))}
        </div>
      </div>

      <div className="mt-8 flex justify-center">
        <div
          role="tablist"
          aria-label="HiristAI product capabilities"
          className="inline-flex flex-wrap items-center justify-center gap-1 rounded-full border border-border bg-surface/95 p-1.5 shadow-[var(--shadow-sm)]"
        >
          {switchbladeTabs.map((tab) => {
            const active = tab.id === current.id;
            return (
              <button
                key={tab.id}
                role="tab"
                type="button"
                aria-selected={active}
                onClick={() => setActiveId(tab.id)}
                className={cn(
                  "rounded-full px-4 py-2 text-sm font-medium transition-colors",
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
