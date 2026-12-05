import * as React from "react";
import { cn } from "@/lib/utils";

export function Container({
  className,
  ...props
}: React.ComponentProps<"div">) {
  return <div className={cn("page-container", className)} {...props} />;
}

export function Section({
  className,
  ...props
}: React.ComponentProps<"section">) {
  return (
    <section
      className={cn("py-[var(--space-section-sm)] md:py-[var(--space-section-lg)]", className)}
      {...props}
    />
  );
}

export function Eyebrow({
  className,
  children,
  ...props
}: React.ComponentProps<"p">) {
  return (
    <p
      className={cn(
        "inline-flex items-center gap-2 rounded-full border border-border bg-surface px-3 py-1 text-xs font-medium text-muted-foreground",
        className,
      )}
      {...props}
    >
      <span className="size-1.5 rounded-full bg-accent-hover" aria-hidden="true" />
      {children}
    </p>
  );
}
