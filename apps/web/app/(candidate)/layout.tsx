import { ClerkProvider } from "@clerk/nextjs";

export const dynamic = "force-dynamic";

export default function CandidateLayout({ children }: { children: React.ReactNode }) {
  return <ClerkProvider afterSignOutUrl="/">{children}</ClerkProvider>;
}
