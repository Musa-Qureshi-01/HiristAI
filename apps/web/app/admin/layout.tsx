import "@/styles/workspace.css";
import { ClerkProvider } from "@clerk/nextjs";

export const dynamic = "force-dynamic";

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return <ClerkProvider afterSignOutUrl="/">{children}</ClerkProvider>;
}
