import Link from "next/link";
import { SignOutButton } from "@clerk/nextjs";

import { NotificationBell } from "@/features/notifications/components/notification-bell";

const destinations = [
  ["/dashboard", "Dashboard"],
  ["/jobs", "Browse jobs"],
  ["/job-alerts", "Job Alerts"],
  ["/resumes", "Resume Studio"],
  ["/applications", "Applications"],
  ["/tracker", "Tracker"],
  ["/follow-ups", "Follow-ups"],
  ["/interviews", "Interviews"],
  ["/calendar", "Calendar"],
  ["/notifications", "Notifications"],
  ["/settings/integrations", "Integrations"],
] as const;

export function CandidateNav({ current }: { current: string }) {
  return (
    <header className="mb-8 flex flex-wrap items-center justify-between gap-4 border-b border-border py-4">
      <Link href="/" className="wordmark">
        Hirist<i>AI</i>
      </Link>
      <nav
        aria-label="Candidate navigation"
        className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm"
      >
        {destinations.map(([href, label]) => (
          <Link
            key={href}
            href={href}
            aria-current={current === href ? "page" : undefined}
            className={
              current === href
                ? "font-semibold underline underline-offset-8"
                : "text-muted-foreground"
            }
          >
            {label}
          </Link>
        ))}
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
