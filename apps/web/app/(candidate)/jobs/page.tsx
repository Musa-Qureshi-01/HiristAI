import { jobFilters } from "@/lib/job-filters";
import { auth } from "@clerk/nextjs/server";
import { redirect } from "next/navigation";

import { JobDiscovery } from "@/components/job-discovery";
import { WorkspaceHeader, WorkspaceLinks } from "@/components/workspace";
import { PersonalizedFeed } from "@/features/personalization/components/personalized-feed";
import { loadJobs, type JobSearchResponse } from "@/lib/jobs";
import { requestErrorMessage } from "@/lib/request-error";

export default async function JobsPage({ searchParams }: PageProps<"/jobs">) {
  const session = await auth();
  if (!session.userId) redirect("/auth/login");

  const params = await searchParams;
  const view =
    params.view === "matches" || params.view === "saved" ? params.view : "jobs";

  const criteria = jobFilters(params);
  const { filters, source, page, roles } = criteria;
  let initial: JobSearchResponse | undefined;
  let initialError: string | undefined;
  if (view === "jobs") {
    try {
      const token = await session.getToken();
      initial = await loadJobs(
        token,
        { ...filters, role: roles, page, source },
        AbortSignal.timeout(10000),
      );
    } catch (error) {
      initialError = requestErrorMessage(
        error,
        "Could not load jobs right now. Please try again.",
      );
    }
  }

  return (
    <>
      <WorkspaceHeader
        title={
          view === "jobs"
            ? "Browse jobs"
            : view === "saved"
              ? "Saved jobs"
              : "Recommendations"
        }
      />
      <WorkspaceLinks
        current={view}
        links={[
          ["jobs", "All openings"],
          ["matches", "Recommended"],
          ["saved", "Saved"],
          ["alerts", "Job alerts"],
        ]}
      />
      {view === "jobs" ? (
        <JobDiscovery
          criteria={criteria}
          initial={initial}
          initialError={initialError}
        />
      ) : (
        <PersonalizedFeed key={view} saved={view === "saved"} />
      )}
    </>
  );
}
