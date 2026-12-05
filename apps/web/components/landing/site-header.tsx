"use client";

import { useEffect, useState } from "react";
import { ArrowRight, ChevronDown, Menu } from "lucide-react";
import { siteConfig } from "@/config/site";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { cn } from "@/lib/utils";

export function SiteHeader() {
  const [productOpen, setProductOpen] = useState(false);

  useEffect(() => {
    if (!productOpen) return;
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") setProductOpen(false);
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [productOpen]);

  return (
    <>
      <div className="bg-accent text-accent-foreground">
        <div className="page-container flex min-h-[var(--banner-height)] items-center justify-center gap-2 py-1.5 text-center text-xs sm:text-sm font-medium">
          <span>{siteConfig.announcement.text}</span>
          <a
            href={siteConfig.announcement.href}
            className="inline-flex items-center gap-1 underline underline-offset-4 hover:opacity-80"
          >
            {siteConfig.announcement.ctaLabel}
            <ArrowRight className="size-3.5" aria-hidden="true" />
          </a>
        </div>
      </div>

      <header className="sticky top-0 z-40 h-[var(--header-height)] bg-surface/80 backdrop-blur-md">
        <div className="page-container flex h-full items-center justify-between gap-4">
          <a href="/" className="wordmark shrink-0">
            Hirist<span className="italic">AI</span>
          </a>

          <nav aria-label="Primary navigation" className="hidden items-center gap-6 md:flex">
            <div className="relative">
              <button
                type="button"
                aria-expanded={productOpen}
                onClick={() => setProductOpen((prev) => !prev)}
                className={cn(
                  "inline-flex items-center gap-1 py-2 text-[15px] font-medium transition-colors",
                  productOpen ? "text-foreground" : "text-muted-foreground hover:text-foreground",
                )}
              >
                Product
                <ChevronDown
                  className={cn("size-4 transition-transform duration-150", productOpen && "rotate-180")}
                  aria-hidden="true"
                />
              </button>
            </div>

            {siteConfig.navLinks.map((item) => (
              <a
                key={item.href}
                href={item.href}
                className="py-2 text-[15px] font-medium text-muted-foreground transition-colors hover:text-foreground"
              >
                {item.label}
              </a>
            ))}
          </nav>

          <div className="hidden items-center gap-2.5 md:flex">
            <Button variant="ghost" size="sm" asChild>
              <a href="/auth/login">Log in</a>
            </Button>
            <Button variant="accent" size="sm" asChild>
              <a href="/auth/signup">Get started free</a>
            </Button>
          </div>

          <Sheet>
            <SheetTrigger asChild>
              <Button variant="ghost" size="icon" className="md:hidden" aria-label="Open menu">
                <Menu className="size-5" />
              </Button>
            </SheetTrigger>
            <SheetContent className="w-[300px] bg-background">
              <SheetTitle className="wordmark mb-6">
                Hirist<span className="italic">AI</span>
              </SheetTitle>
              <nav className="flex flex-col gap-3" aria-label="Mobile navigation">
                <a href="/jobs" className="rounded-lg px-3 py-2 text-base font-medium hover:bg-muted">
                  Job Discovery
                </a>
                {siteConfig.navLinks.map((item) => (
                  <a
                    key={item.href}
                    href={item.href}
                    className="rounded-lg px-3 py-2 text-base font-medium text-muted-foreground hover:bg-muted hover:text-foreground"
                  >
                    {item.label}
                  </a>
                ))}
                <div className="mt-4 flex flex-col gap-2 border-t border-border pt-4">
                  <Button variant="outline" asChild>
                    <a href="/auth/login">Log in</a>
                  </Button>
                  <Button variant="accent" asChild>
                    <a href="/auth/signup">Get started free</a>
                  </Button>
                </div>
              </nav>
            </SheetContent>
          </Sheet>
        </div>

        {productOpen && (
          <>
            <div
              className="fixed inset-0 top-[calc(var(--header-height)+var(--banner-height))] z-30 bg-overlay backdrop-blur-[2px]"
              onClick={() => setProductOpen(false)}
              aria-hidden="true"
            />
            <div className="absolute inset-x-0 top-full z-40 pt-3">
              <div className="page-container">
                <div className="mx-auto max-w-3xl rounded-2xl border border-border bg-surface p-6 shadow-[var(--shadow-md)]">
                  <div className="grid gap-4 sm:grid-cols-2">
                    {siteConfig.productMenu.map((item) => (
                      <a
                        key={item.title}
                        href={item.href}
                        onClick={() => setProductOpen(false)}
                        className="group rounded-xl border border-transparent p-3.5 transition-colors hover:border-border hover:bg-surface-subtle"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-medium text-foreground">{item.title}</span>
                          <Badge variant={item.status === "Live" ? "success" : "outline"}>
                            {item.status}
                          </Badge>
                        </div>
                        <p className="mt-1 text-sm text-muted-foreground">{item.description}</p>
                      </a>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          </>
        )}
      </header>
    </>
  );
}
