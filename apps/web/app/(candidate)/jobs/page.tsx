import { auth } from "@clerk/nextjs/server";
import { SignOutButton } from "@clerk/nextjs";
import { redirect } from "next/navigation";
import { JobDiscovery } from "@/components/job-discovery";
import { Button } from "@/components/ui/button";
import { loadJobs, type JobSearchResponse } from "@/lib/jobs";
import { requestErrorMessage } from "@/lib/request-error";

export default async function JobsPage() {
  const session = await auth();
  if (!session.userId) redirect("/auth/login");

  let initial: JobSearchResponse | undefined;
  let initialError: string | undefined;
  try {
    const token = await session.getToken();
    initial = await loadJobs(token, undefined, AbortSignal.timeout(10000));
  } catch (error) {
    initialError = requestErrorMessage(error, "Could not load jobs right now. Please try again.");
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
        Search openings from employer career sites and job boards.
      </p>
      <JobDiscovery initial={initial} initialError={initialError} />
    </main>
  );
}
