import { auth } from "@clerk/nextjs/server";
import { SignOutButton } from "@clerk/nextjs";
import { redirect } from "next/navigation";
import { JobDiscovery } from "@/components/job-discovery";
import { Button } from "@/components/ui/button";
import { jobsSearchUrl, type JobSearchResponse } from "@/lib/jobs";

export default async function JobsPage() {
  const session = await auth();
  if (!session.userId) redirect("/auth/login");

  let initial: JobSearchResponse = { items: [], total: 0, page: 1, page_size: 20 };
  try {
    const token = await session.getToken();
    const res = await fetch(jobsSearchUrl(), {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
      signal: AbortSignal.timeout(10000),
    });
    if (res.ok) {
      initial = await res.json();
    }
  } catch {
    // Render empty state; client component surfaces retry controls.
  }

  return (
    <main className="mx-auto max-w-4xl px-5 py-10 md:py-12">
      <div className="mb-10 flex items-center justify-between border-b border-border pb-4">
        <a href="/" className="wordmark">
          Hirist<span className="italic">AI</span>
        </a>
        <div className="flex items-center gap-2">
          <Button variant="ghost" size="sm" asChild>
            <a href="/dashboard">Dashboard</a>
          </Button>
          <SignOutButton>
            <Button variant="ghost" size="sm">Sign out</Button>
          </SignOutButton>
        </div>
      </div>
      <h1 className="heading-sub">Job discovery</h1>
      <p className="mt-2 mb-8 text-sm text-muted-foreground">
        Search verified openings from direct ATS feeds and permitted sources.
      </p>
      <JobDiscovery initial={initial} />
    </main>
  );
}
