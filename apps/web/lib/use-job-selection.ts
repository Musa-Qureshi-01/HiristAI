"use client";
import { useSearchParams } from "next/navigation";
import { useState, useEffect } from "react";
import { jobDetailUrl, type JobDetail, type MetadataJob } from "./jobs";
import { recommendationsUrl } from "@/features/personalization/api/client";
import type { RecommendationItem } from "@/features/personalization/types";
type JobOption = Pick<RecommendationItem, "job_id" | "title" | "company_name">;
export function useJobSelection(request: (url: string) => Promise<Response>) {
  const job = useSearchParams().get("job") ?? "";
  const [jobs, setJobs] = useState<JobOption[]>([]);
  const [selectedJobId, setSelectedJobId] = useState("");
  useEffect(() => {
    let current = true;
    async function load() {
      const res = await request(recommendationsUrl({ page_size: 20 }));
      const items: JobOption[] = res.ok ? ((await res.json()).items ?? []) : [];
      if (job && !items.some((i) => i.job_id === job)) {
        const detail = await request(jobDetailUrl(encodeURIComponent(job)));
        if (detail.ok) {
          const j: JobDetail | MetadataJob = await detail.json();
          if (!("metadata_only" in j) && !j.application_path_managed)
            items.unshift({
              job_id: j.id,
              title: j.title,
              company_name: j.company_name,
            });
        }
      }
      if (current) {
        setJobs(items);
        setSelectedJobId(
          job
            ? (items.find((i) => i.job_id === job)?.job_id ?? "")
            : (items[0]?.job_id ?? ""),
        );
      }
    }
    void load();
    return () => {
      current = false;
    };
  }, [request, job]);
  return { jobs, selectedJobId, setSelectedJobId };
}
