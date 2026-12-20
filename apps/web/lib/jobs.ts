import { requireOk } from "./request-error";

export type JobSummary = {
  id: string;
  title: string;
  company_name: string;
  canonical_url: string;
  location_raw: string | null;
  country: string | null;
  region: string;
  remote_type: string;
  employment_type: string;
  seniority: string;
  salary_min: number | null;
  salary_max: number | null;
  salary_currency: string | null;
  skills: string[];
  status: string;
  verification_status: string;
  ghost_risk_score: number;
  posted_at: string | null;
  first_seen_at: string;
  last_seen_at: string;
  source_board?: "naukri" | "indeed" | "linkedin" | "glassdoor" | "bayt" | null;
  source_remote?: "himalayas" | "jobicy" | "remoteok" | "weworkremotely" | null;
  source_attribution?: string | null;
  external_apply_url?: string | null;
  degree_requirement?: "btech_or_equivalent_listed" | "unknown" | null;
};

export type GhostRiskSignal = {
  code: string;
  weight: number;
  explanation: string;
};

export type JobProvenance = {
  source_id: string;
  external_id: string;
  source_url: string;
  first_seen_at: string;
  last_seen_at: string;
};

export type JobDetail = JobSummary & {
  apply_url: string | null;
  application_path_managed?: boolean;
  application_path?: {
    job_id: string;
    path_id: string;
    source_observation_id: string;
    source_board: "naukri" | "indeed" | "linkedin" | "glassdoor" | "bayt";
    destination_label: string;
    url: string;
    verified_at: string;
  } | null;
  description_text: string;
  experience_min_years: number | null;
  qualifications: string[];
  ghost_risk_signals: GhostRiskSignal[];
  last_verified_at: string | null;
  provenance: JobProvenance[];
};

export type MetadataJob = {
  metadata_only: true;
  id: string;
  title: string;
  company_name: string;
  location_raw: string | null;
  apply_url: string;
};

export type JobSearchResponse = {
  items: (MetadataJob | JobSummary)[];
  total: number;
  page: number;
  page_size: number;
};

export function jobsSearchUrl(
  params?: Record<string, string | number | string[] | undefined>,
) {
  const base = process.env.NEXT_PUBLIC_GATEWAY_URL || "http://localhost:4000";
  const url = new URL("/api/v1/job-ingestion/jobs", base);
  if (params) {
    for (const [k, v] of Object.entries(params)) {
      if (Array.isArray(v)) {
        for (const item of v) {
          if (item !== "") url.searchParams.append(k, item);
        }
      } else if (v !== undefined && v !== "") {
        url.searchParams.set(k, String(v));
      }
    }
  }
  return url.href;
}

export function jobDetailUrl(jobId: string) {
  const base = process.env.NEXT_PUBLIC_GATEWAY_URL || "http://localhost:4000";
  return new URL(`/api/v1/job-ingestion/jobs/${jobId}`, base).href;
}

export async function loadJobs(
  token: string | null,
  params?: Parameters<typeof jobsSearchUrl>[0],
  signal?: AbortSignal,
): Promise<JobSearchResponse> {
  const response = await fetch(jobsSearchUrl(params), {
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
    signal,
  });
  requireOk(response, "Could not load jobs right now. Please try again.");
  return response.json();
}
