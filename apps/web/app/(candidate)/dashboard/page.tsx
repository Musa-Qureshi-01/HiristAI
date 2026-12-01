import { CandidatePage } from "@/components/candidate-page";
export default async function Dashboard({
  searchParams,
}: PageProps<"/dashboard">) {
  const { resume } = await searchParams;
  const uploadNotice =
    resume === "uploaded" || resume === "failed" ? resume : undefined;
  return <CandidatePage dashboard uploadNotice={uploadNotice} />;
}
