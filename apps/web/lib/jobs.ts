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
  description_text: string;
  experience_min_years: number | null;
  qualifications: string[];
  ghost_risk_signals: GhostRiskSignal[];
  last_verified_at: string | null;
  provenance: JobProvenance[];
};

export type JobSearchResponse = {
  items: JobSummary[];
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
