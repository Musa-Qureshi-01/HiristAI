import { auth } from "@clerk/nextjs/server";
import { SignOutButton } from "@clerk/nextjs";
import { redirect } from "next/navigation";
import { ProfileEditor } from "./profile-editor";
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
  const canOpenDashboard = profile.preferences !== null;
  if (dashboard !== canOpenDashboard)
    redirect(canOpenDashboard ? "/dashboard" : "/profile-setup");
  return (
    <main className="mx-auto max-w-2xl px-5 py-10 md:py-16">
      <div className="mb-12 flex items-center justify-between">
        <a href="/" className="wordmark">
          Hirist<span className="text-primary">AI</span>
        </a>
        <SignOutButton>
          <Button variant="ghost">Sign out</Button>
        </SignOutButton>
      </div>
      <h1 className="text-4xl font-semibold tracking-tight">
        {dashboard ? "Welcome to your dashboard" : "Set up your job search"}
      </h1>
      <p className="mt-3 mb-8 text-muted-foreground">
        {dashboard
          ? "Manage your job preferences and résumé."
          : "Tell us which roles you’re looking for, then add your résumé to finish setup."}
      </p>
      {notification}
      <ProfileEditor initial={profile} />
    </main>
  );
}
