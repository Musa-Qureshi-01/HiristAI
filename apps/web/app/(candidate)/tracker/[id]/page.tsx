import { auth } from "@clerk/nextjs/server";
import { redirect } from "next/navigation";

import { CandidateNav } from "@/components/candidate-nav";
import { TrackerDetailWorkspace } from "@/features/application-tracker/components/tracker-detail-workspace";

export default async function TrackerDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { userId } = await auth();
  if (!userId) {
    redirect("/auth/signin");
  }
  const { id } = await params;
  return (
    <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
      <CandidateNav current="/tracker" />
      <TrackerDetailWorkspace trackingId={id} />
    </div>
  );
}
