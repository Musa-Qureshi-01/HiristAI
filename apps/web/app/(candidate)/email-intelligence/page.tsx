import { SignOutButton } from "@clerk/nextjs";
import { auth } from "@clerk/nextjs/server";
import { redirect } from "next/navigation";

import { Button } from "@/components/ui/button";
import { EmailIntelligenceWorkspace } from "@/features/email-intelligence/components/email-intelligence-workspace";

export default async function EmailIntelligencePage() {
  const { userId } = await auth();
  if (!userId) redirect("/auth/signin");

  return (
    <main className="mx-auto max-w-6xl px-5 py-10 md:py-14">
      <div className="mb-8 flex items-center justify-between border-b border-border pb-4">
        <a href="/" className="wordmark">
          Hirist<span className="italic">AI</span>
        </a>
        <div className="flex items-center gap-2">
          <Button variant="ghost" size="sm" asChild><a href="/dashboard">Dashboard</a></Button>
          <Button variant="ghost" size="sm" asChild><a href="/applications">Applications</a></Button>
          <Button variant="ghost" size="sm" asChild><a href="/responses">Responses</a></Button>
          <Button variant="ghost" size="sm" asChild><a href="/settings/integrations">Integrations</a></Button>
          <SignOutButton><Button variant="ghost" size="sm">Sign out</Button></SignOutButton>
        </div>
      </div>
      <EmailIntelligenceWorkspace />
    </main>
  );
}

