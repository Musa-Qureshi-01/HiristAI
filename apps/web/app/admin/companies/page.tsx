import { CompanyDirectory } from "@/components/admin/company-directory";
import { auth } from "@clerk/nextjs/server";
import { redirect } from "next/navigation";

export default async function AdminCompaniesPage() {
  const session = await auth();
  if (!session.userId) redirect("/auth/login");
  return <CompanyDirectory />;
}
