import { auth } from "@clerk/nextjs/server";
import { redirect } from "next/navigation";

import { CandidateNav } from "@/components/candidate-nav";
import { NotificationsWorkspace } from "@/features/notifications/components/notifications-workspace";

export default async function NotificationsPage() {
  const { userId } = await auth();
  if (!userId) redirect("/auth/signin");
  return (
    <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
      <CandidateNav current="/notifications" />
      <NotificationsWorkspace />
    </div>
  );
}
