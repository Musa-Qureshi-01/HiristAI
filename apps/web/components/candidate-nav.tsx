import Link from "next/link";
import { SignOutButton } from "@clerk/nextjs";
import { ChevronDown } from "lucide-react";

import { NotificationBell } from "@/features/notifications/components/notification-bell";

type NavItem = { href: string; label: string };
type NavGroup = { label: string; items: NavItem[] };

const NAV_GROUPS: NavGroup[] = [
  {
    label: "Workspace",
    items: [
      { href: "/dashboard", label: "Dashboard" },
      { href: "/jobs", label: "Browse Jobs" },
      { href: "/resumes", label: "Resume Studio" },
      { href: "/applications", label: "Applications" },
    ],
  },
  {
    label: "Career Management",
    items: [
      { href: "/tracker", label: "Application Tracker" },
      { href: "/interviews", label: "Interviews & Assessments" },
      { href: "/calendar", label: "Calendar" },
      { href: "/follow-ups", label: "Follow-ups" },
    ],
  },
  {
    label: "Intelligence",
    items: [
      { href: "/analytics", label: "Career Analytics" },
      { href: "/job-alerts", label: "Job Alerts" },
      { href: "/email-intelligence", label: "Email Intelligence" },
      { href: "/responses", label: "Response Intelligence" },
    ],
  },
  {
    label: "Account",
    items: [
      { href: "/notifications", label: "Notifications" },
      { href: "/settings/notifications", label: "Notification Settings" },
      { href: "/settings/integrations", label: "Integrations" },
      { href: "/profile-setup", label: "Profile Setup" },
    ],
  },
];

export function CandidateNav({ current }: { current: string }) {
  return (
    <header className="mb-8 flex flex-wrap items-center justify-between gap-4 border-b border-border py-4">
      <div className="flex items-center gap-6">
        <Link href="/dashboard" className="wordmark">
          Hirist<i>AI</i>
        </Link>
        <div className="hidden items-center gap-4 text-sm md:flex">
          <Link
            href="/dashboard"
            aria-current={current === "/dashboard" ? "page" : undefined}
            className={
              current === "/dashboard"
                ? "font-semibold underline underline-offset-8"
                : "text-muted-foreground hover:text-foreground"
            }
          >
            Dashboard
          </Link>
          <Link
            href="/jobs"
            aria-current={current === "/jobs" ? "page" : undefined}
            className={
              current === "/jobs"
                ? "font-semibold underline underline-offset-8"
                : "text-muted-foreground hover:text-foreground"
            }
          >
            Jobs
          </Link>
          <Link
            href="/analytics"
            aria-current={current === "/analytics" ? "page" : undefined}
            className={
              current === "/analytics"
                ? "font-semibold underline underline-offset-8"
                : "text-muted-foreground hover:text-foreground"
            }
          >
            Analytics
          </Link>
        </div>
      </div>

      <nav
        aria-label="Candidate navigation"
        className="flex flex-wrap items-center gap-x-3 gap-y-2 text-sm"
      >
        {NAV_GROUPS.map((group) => {
          const hasActive = group.items.some((i) => i.href === current);
          return (
            <details key={group.label} className="group relative">
              <summary
                className={`flex cursor-pointer list-none items-center gap-1 rounded-md px-2 py-1 text-sm ${
                  hasActive
                    ? "font-semibold text-foreground underline underline-offset-8"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                {group.label}
                <ChevronDown className="h-3.5 w-3.5" />
              </summary>
              <div className="absolute right-0 z-40 mt-2 w-56 rounded-xl border border-border bg-card p-1.5 shadow-lg">
                {group.items.map((item) => (
                  <Link
                    key={item.href}
                    href={item.href}
                    aria-current={current === item.href ? "page" : undefined}
                    className={`block rounded-lg px-3 py-2 text-xs ${
                      current === item.href
                        ? "bg-primary font-semibold text-primary-foreground"
                        : "text-foreground hover:bg-muted"
                    }`}
                  >
                    {item.label}
                  </Link>
                ))}
              </div>
            </details>
          );
        })}
        <NotificationBell />
        <SignOutButton>
          <button className="cursor-pointer underline-offset-4 hover:underline">
            Sign out
          </button>
        </SignOutButton>
      </nav>
    </header>
  );
}
