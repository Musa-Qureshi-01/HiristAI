"use client";
import { Menu } from "lucide-react";
import { navigation } from "@/content/landing";
import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetTrigger,
  SheetContent,
  SheetTitle,
  SheetDescription,
  SheetClose,
} from "@/components/ui/sheet";

export function SiteHeader() {
  return (
    <header className="site-header">
      <div className="page-width flex min-h-16 items-center justify-between gap-4">
        <a
          href="#top"
          aria-label="HiristAI home"
          className="wordmark rounded-sm"
        >
          Hirist<span className="text-primary">AI</span>
          <span className="wordmark-dot" />
        </a>
        <nav
          aria-label="Main navigation"
          className="hidden items-center gap-8 md:flex"
        >
          {navigation.map((link) => (
            <a
              key={link.href}
              href={link.href}
              className="text-sm text-muted-foreground transition-colors hover:text-primary"
            >
              {link.label}
            </a>
          ))}
        </nav>
        <div className="hidden items-center gap-2 md:flex">
          <Button
            variant="ghost"
            disabled
            title="Login will be available at launch"
          >
            Log in
          </Button>
          <Button disabled title="Sign up will be available at launch">
            Sign up
          </Button>
        </div>
        <Sheet>
          <SheetTrigger asChild>
            <Button
              variant="ghost"
              aria-label="Open navigation"
              className="px-3 md:hidden"
            >
              <Menu aria-hidden="true" />
            </Button>
          </SheetTrigger>
          <SheetContent>
            <SheetTitle className="wordmark">HiristAI</SheetTitle>
            <SheetDescription className="text-sm text-muted-foreground">
              Explore what we’re building.
            </SheetDescription>
            <nav aria-label="Mobile navigation" className="flex flex-col gap-3">
              {navigation.map((link) => (
                <SheetClose asChild key={link.href}>
                  <a className="rounded-md py-3 text-lg" href={link.href}>
                    {link.label}
                  </a>
                </SheetClose>
              ))}
              <div className="mt-3 grid grid-cols-2 gap-3 border-t border-border pt-6">
                <Button
                  variant="outline"
                  disabled
                  title="Login will be available at launch"
                >
                  Log in
                </Button>
                <Button disabled title="Sign up will be available at launch">
                  Sign up
                </Button>
              </div>
              <p className="text-xs text-muted-foreground">
                Login and sign up will be available at launch.
              </p>
            </nav>
          </SheetContent>
        </Sheet>
      </div>
    </header>
  );
}
