import { auth } from "@clerk/nextjs/server";
import { SignOutButton } from "@clerk/nextjs";
import { redirect } from "next/navigation";
import {SettingsLinks,WorkspaceHeader,WorkspaceLinks} from "./workspace";
import Link from "next/link";
import { routes } from "@/config/workspaces";
import { ProfileEditor } from "./profile-editor";
import { UnifiedDashboard } from "@/features/dashboard/components/unified-dashboard";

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
  const path = dashboard ? routes.dashboard : routes.profile;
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
      <section className="mx-auto max-w-lg space-y-6 px-6 py-24">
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
      </section>
    );
  }

 if(!dashboard)return <div className="max-w-3xl"><WorkspaceHeader title={profile.complete?"Profile & preferences":"Set up your job search"} description="Choose target roles, locations and work preferences, then manage your source résumé."/><SettingsLinks current="profile"/><ProfileEditor initial={profile} dashboard={profile.complete}/><Link className="my-4 inline-block underline" href={routes.jobs}>Browse jobs →</Link><div className="ws-panel mt-5 text-sm"><h2 className="font-semibold">Account & privacy</h2><p className="my-2">Use your account menu to manage sign-in and sessions. Review provider permissions or disconnect accounts in Integrations.</p><Link className="underline" href={routes.integrations}>Review connected accounts</Link></div></div>
 return <><WorkspaceHeader title="Dashboard" description="Your applications, upcoming interviews and next steps."><Button asChild variant="accent"><Link href={routes.jobs}>Browse jobs →</Link></Button></WorkspaceHeader>
 {notification}
 {(!profile.complete)&&<Link className="ws-panel mb-5 block text-sm font-medium underline" href={routes.profile}>Finish your profile to improve job matches →</Link>}
 <UnifiedDashboard/>
 <WorkspaceLinks links={[["profile","Edit profile"],["resumes","Open résumé studio"],["saved","Saved jobs"]]}/></>
}