import { auth } from "@clerk/nextjs/server";
import { redirect } from "next/navigation";

import { CandidateNav } from "@/components/candidate-nav";
import { InterviewsWorkspace } from "@/features/interviews/components/interviews-workspace";

export default async function InterviewsPage() {
  const { userId } = await auth();
  if (!userId) {
    redirect("/auth/signin");
  }
  return (
    <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
      <CandidateNav current="/interviews" />
      <InterviewsWorkspace />
    </div>
  );
}
