import { auth } from "@clerk/nextjs/server";
import { SignOutButton } from "@clerk/nextjs";
import { redirect } from "next/navigation";
import { CandidateNav } from "./candidate-nav";
import { ProfileEditor } from "./profile-editor";
import { UnifiedDashboard } from "@/features/dashboard/components/unified-dashboard";
import { PersonalizedFeed } from "@/features/personalization/components/personalized-feed";
import { Button } from "./ui/button";
import { profileUrl, type Profile } from "@/lib/profile";

export async function CandidatePage({
  dashboard,
  uploadNotice,
}: {
  dashboard: boolean;
  uploadNotice?: "uploaded" | "failed";
}) {
  const session = await auth();
  if (!session.userId) redirect("/auth/login");
  const path = dashboard ? "/dashboard" : "/profile-setup";
  const notification = uploadNotice && (
    <p
      role={uploadNotice === "failed" ? "alert" : "status"}
      className="mb-6 rounded-lg border border-border p-4"
    >
      {uploadNotice === "failed"
        ? "We couldn’t confirm your résumé upload. Please try again below."
        : "Your résumé was uploaded successfully."}
    </p>
  );
  let profile: Profile;
  try {
    const token = await session.getToken();
    const result = await fetch(profileUrl(), {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
      signal: AbortSignal.timeout(10000),
    });
    if (!result.ok) throw new Error();
    profile = await result.json();
    if (typeof profile.complete !== "boolean") throw new Error();
  } catch {
    return (
      <main className="mx-auto max-w-lg space-y-6 px-6 py-24">
        {notification}
        <h1 className="text-3xl font-semibold">
          Your profile couldn’t be loaded
        </h1>
        <p>
          Your saved information will be available when the connection returns.
        </p>
        <Button asChild>
          <a href={path}>Try again</a>
        </Button>{" "}
        <SignOutButton />
      </main>
    );
  }
  if (!dashboard && profile.complete) redirect("/dashboard");
  return (
    <main className={dashboard ? "mx-auto max-w-6xl px-5 py-6 md:py-10" : "mx-auto max-w-2xl px-5 py-10 md:py-16"}>
      {dashboard ? (
        <CandidateNav current="/dashboard" />
      ) : (
        <div className="mb-10 flex items-center justify-between border-b border-border pb-4">
          <a href="/" className="wordmark">
            Hirist<span className="italic">AI</span>
          </a>
          <SignOutButton>
            <Button variant="ghost" size="sm">Sign out</Button>
          </SignOutButton>
        </div>
      )}
      <h1 className="heading-sub">
        {dashboard ? "Candidate command center" : "Set up your job search"}
      </h1>
      <p className="mt-2 mb-8 text-sm text-muted-foreground">
        {dashboard
          ? "Review urgent actions, application metrics, matched jobs, and your résumé."
          : "Tell us which roles you’re looking for, then add your résumé to finish setup."}
      </p>
      {notification}
      {dashboard && <UnifiedDashboard />}
      <ProfileEditor initial={profile} dashboard={dashboard} />
      {dashboard && <PersonalizedFeed />}
    </main>
  );
}
