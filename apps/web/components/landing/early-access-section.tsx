"use client";
import { useRef, useState, type FormEvent } from "react";
import { ArrowUpRight, CircleCheck, LockKeyhole } from "lucide-react";
import { earlyAccess, hero } from "@/content/landing";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/input";

export function EarlyAccessSection() {
  const [email, setEmail] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);
  const [state, setState] = useState<"idle" | "invalid" | "complete">("idle");
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const valid = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim());
    setState(valid ? "complete" : "invalid");
    if (!valid) inputRef.current?.focus();
  }
  return (
    <section id="early-access" className="early-section">
      <div className="page-width grid items-center gap-10 lg:grid-cols-2">
        <div>
          <p className="eyebrow">A small beginning. A better direction.</p>
          <h2 className="section-title mt-5 max-w-lg">{earlyAccess.title}</h2>
          <p className="mt-5 max-w-lg text-base leading-7 text-muted-foreground">
            {earlyAccess.description}
          </p>
        </div>
        <div className="rounded-2xl border border-border bg-background p-6 sm:p-8">
          <span className="tag">Early access · Design preview</span>
          <form onSubmit={submit} noValidate className="mt-6">
            <Label htmlFor="early-email">Email address</Label>
            <div className="mt-2 flex flex-col gap-3 sm:flex-row">
              <Input
                ref={inputRef}
                id="early-email"
                name="email"
                type="email"
                inputMode="email"
                autoComplete="off"
                placeholder="you@example.com"
                value={email}
                onChange={(e) => {
                  setEmail(e.target.value);
                  setState("idle");
                }}
                aria-invalid={state === "invalid"}
                aria-describedby={
                  state === "invalid"
                    ? "email-error email-notice"
                    : "email-notice"
                }
                required
              />
              <Button type="submit" className="shrink-0">
                {hero.primary}
                <ArrowUpRight aria-hidden="true" />
              </Button>
            </div>
            {state === "invalid" && (
              <p
                id="email-error"
                role="alert"
                className="mt-3 text-sm text-destructive"
              >
                {earlyAccess.invalid}
              </p>
            )}
            <div role="status" aria-live="polite">
              {state === "complete" && (
                <p className="mt-4 flex items-center gap-2 text-sm text-primary">
                  <CircleCheck aria-hidden="true" className="size-4 shrink-0" />
                  {earlyAccess.result}
                </p>
              )}
            </div>
            <p
              id="email-notice"
              className="mt-4 flex items-start gap-2 text-xs leading-5 text-muted-foreground"
            >
              <LockKeyhole
                aria-hidden="true"
                className="mt-0.5 size-3.5 shrink-0"
              />
              {earlyAccess.notice}
            </p>
          </form>
        </div>
      </div>
    </section>
  );
}
