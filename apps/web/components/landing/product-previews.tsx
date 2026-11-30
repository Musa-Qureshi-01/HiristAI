import {
  ArrowDown,
  ArrowUpRight,
  Check,
  CheckCheck,
  Circle,
  FileText,
  Layers3,
  MapPin,
  Search,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { exampleRole as role } from "@/content/landing";

function PreviewLabel({ children }: { children: React.ReactNode }) {
  return (
    <div className="preview-caption">
      <span className="status-dot" />
      {children}
      <span className="ml-auto font-mono text-[10px] tracking-wider">
        ILLUSTRATIVE
      </span>
    </div>
  );
}
export function HeroPreview() {
  return (
    <figure
      className="hero-product"
      aria-label="Product preview showing a fictional role, application materials, and next step"
    >
      <div className="flex items-center justify-between gap-4 border-b border-border px-5 py-3">
        <div className="flex items-center gap-2 text-xs font-medium">
          <Layers3 className="size-4 text-primary" aria-hidden="true" />
          Your next opportunity
        </div>
        <figcaption className="text-[11px] text-muted-foreground">
          Product preview · Fictional example
        </figcaption>
      </div>
      <div className="grid gap-5 p-5 md:grid-cols-[1.25fr_1fr_1fr]">
        <div className="hero-preview-cell">
          <span className="preview-step">
            <Search className="size-3.5" aria-hidden="true" />
            Discover
          </span>
          <div className="mt-4 flex items-center gap-3">
            <div className="company-mark">e.</div>
            <div>
              <p className="text-sm font-semibold">{role.title}</p>
              <p className="mt-1 text-xs text-muted-foreground">
                {role.company} · {role.location}
              </p>
            </div>
          </div>
          <p className="mt-4 flex items-center gap-2 text-xs text-primary">
            <Check className="size-3.5" aria-hidden="true" />
            {role.reasons[0]}
          </p>
        </div>
        <div className="hero-preview-cell">
          <span className="preview-step">
            <FileText className="size-3.5" aria-hidden="true" />
            Prepare
          </span>
          <div className="mt-4 flex items-center gap-3">
            <FileText
              className="size-8 text-primary"
              strokeWidth={1.25}
              aria-hidden="true"
            />
            <div>
              <p className="text-sm font-medium">Application materials</p>
              <p className="mt-1 text-xs text-muted-foreground">
                Tailored to this opportunity
              </p>
            </div>
          </div>
          <p className="mt-4 text-xs text-primary">Ready for your review</p>
        </div>
        <div className="hero-preview-cell">
          <span className="preview-step">
            <CheckCheck className="size-3.5" aria-hidden="true" />
            Track
          </span>
          <p className="mt-4 text-sm font-medium">Ready to submit</p>
          <p className="mt-2 text-xs leading-5 text-muted-foreground">
            Your next step: review the employer’s form.
          </p>
          <div className="mt-4 flex gap-1.5" aria-hidden="true">
            {[0, 1, 2, 3].map((i) => (
              <span
                key={i}
                className={
                  i < 3
                    ? "h-1.5 flex-1 rounded-full bg-primary"
                    : "h-1.5 flex-1 rounded-full bg-border"
                }
              />
            ))}
          </div>
        </div>
      </div>
    </figure>
  );
}
export function DiscoverPreview() {
  return (
    <figure className="product-stage">
      <PreviewLabel>Opportunity workspace</PreviewLabel>
      <div className="flex items-center gap-2 border-b border-border px-5 py-4 text-xs text-muted-foreground">
        <Search className="size-4" aria-hidden="true" />
        Your next role starts with a good fit.
      </div>
      <div className="p-5 sm:p-7">
        <div className="flex items-center justify-between">
          <div className="company-mark large">e.</div>
          <span className="tag">Illustrative role</span>
        </div>
        <h3 className="mt-5 text-xl font-semibold">{role.title}</h3>
        <p className="mt-2 text-sm text-muted-foreground">{role.company}</p>
        <p className="mt-3 flex items-center gap-2 text-xs text-muted-foreground">
          <MapPin className="size-3.5" aria-hidden="true" />
          {role.location} · {role.mode}
        </p>
        <div className="mt-6 rounded-xl bg-accent p-5">
          <p className="mb-3 text-xs font-semibold text-primary">Why it fits</p>
          {role.reasons.map((reason) => (
            <p key={reason} className="mt-2 flex items-center gap-2 text-sm">
              <Check
                className="size-4 shrink-0 text-primary"
                aria-hidden="true"
              />
              {reason}
            </p>
          ))}
        </div>
        <div className="my-5 border-l-2 border-border pl-4">
          <p className="text-xs font-medium">Worth checking</p>
          <p className="mt-1 text-sm text-muted-foreground">{role.gap}</p>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-4 border-t border-border pt-5 text-xs">
          <span className="flex items-center gap-2 font-medium text-primary">
            View original listing
            <ArrowUpRight className="size-3.5" aria-hidden="true" />
          </span>
          <span className="text-muted-foreground">Save role</span>
        </div>
      </div>
      <figcaption className="sr-only">
        A fictional role illustrating source information, match reasons, and a
        skill to check. This is not a live opening.
      </figcaption>
    </figure>
  );
}
export function PreparePreview() {
  return (
    <figure className="product-stage">
      <PreviewLabel>Application materials</PreviewLabel>
      <div className="flex items-center gap-3 border-b border-border px-5 py-4">
        <FileText className="size-4 text-primary" aria-hidden="true" />
        <p className="text-xs font-medium">
          Your experience, thoughtfully presented
        </p>
      </div>
      <div className="space-y-5 p-5 sm:p-7">
        <div>
          <p className="mb-3 text-[11px] font-medium uppercase tracking-[.12em] text-muted-foreground">
            Original
          </p>
          <div className="rounded-lg border border-border p-4 text-sm leading-7 text-muted-foreground">
            Built React interfaces and worked with the design team on reusable
            components.
          </div>
        </div>
        <div className="flex justify-center text-muted-foreground">
          <ArrowDown className="size-4" aria-hidden="true" />
        </div>
        <div>
          <p className="mb-3 flex items-center gap-2 text-[11px] font-medium uppercase tracking-[.12em] text-primary">
            <Sparkles className="size-3.5" aria-hidden="true" />
            Suggested revision
          </p>
          <div className="rounded-lg border border-primary/20 bg-accent p-4 text-sm leading-7">
            Developed reusable React components in collaboration with the design
            team.
          </div>
        </div>
        <div className="flex flex-wrap gap-2 text-xs">
          <span className="rounded-md bg-primary px-3 py-2 text-primary-foreground">
            Accept change
          </span>
          <span className="rounded-md border border-border px-3 py-2">
            Keep original
          </span>
        </div>
        <p className="flex items-start gap-2 border-t border-border pt-4 text-xs leading-5 text-muted-foreground">
          <ShieldCheck
            className="mt-0.5 size-4 shrink-0 text-primary"
            aria-hidden="true"
          />
          You review the materials. You decide when to submit.
        </p>
      </div>
      <figcaption className="sr-only">
        Product preview with fictional resume text. Review controls are
        illustrative.
      </figcaption>
    </figure>
  );
}
export function TrackPreview() {
  const states = ["Saved", "Preparing", "Ready to submit", "Applied"];
  return (
    <figure className="product-stage">
      <PreviewLabel>Application progress</PreviewLabel>
      <div className="p-5 sm:p-7">
        <div className="flex items-center justify-between">
          <h3 className="text-lg font-semibold">Applications</h3>
          <span className="tag">Product preview</span>
        </div>
        <div className="mt-6 flex gap-4 border-b border-border pb-4 text-[11px] text-muted-foreground">
          <span className="font-medium text-primary">Activity</span>
          <span>Application materials</span>
          <span>Notes</span>
        </div>
        <div className="my-6 flex items-center gap-3">
          <div className="company-mark">e.</div>
          <div>
            <p className="text-sm font-semibold">{role.title}</p>
            <p className="mt-1 text-xs text-muted-foreground">{role.company}</p>
          </div>
        </div>
        <ol>
          {states.map((state, i) => (
            <li
              key={state}
              className="relative flex items-start gap-4 pb-6 last:pb-0"
            >
              {i < 3 && (
                <span
                  className="absolute left-[11px] top-6 h-[calc(100%-24px)] w-px bg-border"
                  aria-hidden="true"
                />
              )}
              <span
                className={i === 2 ? "timeline-dot active" : "timeline-dot"}
              >
                {i < 2 ? (
                  <Check className="size-3" aria-hidden="true" />
                ) : (
                  <Circle className="size-2" aria-hidden="true" />
                )}
              </span>
              <div className="pt-0.5">
                <p
                  className={
                    i === 2
                      ? "text-sm font-semibold text-primary"
                      : "text-sm text-muted-foreground"
                  }
                >
                  {state}
                </p>
                {i === 2 && (
                  <p className="mt-1 max-w-56 text-xs leading-5 text-muted-foreground">
                    Next step: review the employer’s form.
                  </p>
                )}
              </div>
            </li>
          ))}
        </ol>
        <p className="mt-6 border-t border-border pt-4 text-xs leading-5 text-muted-foreground">
          Preparation and submission are recorded separately.
        </p>
      </div>
      <figcaption className="sr-only">
        Fictional timeline at Ready to submit. No application has been
        submitted.
      </figcaption>
    </figure>
  );
}
