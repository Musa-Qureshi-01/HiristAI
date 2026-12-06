export type RecommendationItem = {
  job_id: string;
  title: string;
  company_name: string;
  canonical_url: string;
  location_raw: string | null;
  region: string;
  remote_type: string;
  posted_at: string | null;
  rank_score: number;
  eligibility_status: "eligible" | "ineligible" | "uncertain";
  evidence_confidence: number;
  bucket: string;
  status: "active" | "saved" | "dismissed" | "unavailable";
  stale: boolean;
  reasons: string[];
  skills: string[];
  skill_gaps: string[];
};

export type RecommendationFeed = {
  items: RecommendationItem[];
  total: number;
  page: number;
  page_size: number;
  context_version: number | null;
  stale_count: number;
};

export type MatchDetail = {
  job_id: string;
  title: string;
  company_name: string;
  canonical_url: string;
  location_raw: string | null;
  remote_type: string;
  description_text: string;
  overall_score: number;
  deterministic_score: number;
  semantic_score: number | null;
  eligibility_status: "eligible" | "ineligible" | "uncertain";
  eligibility_reasons: string[];
  evidence_confidence: number;
  dimension_scores: Record<string, number | null>;
  matched_requirements: string[];
  skill_gaps: string[];
  unknown_requirements: string[];
  ai_summary: string | null;
  evidence_refs: string[];
  evaluation_mode: string;
};

export type CandidateEvidenceItem = {
  id: string;
  category: string;
  title: string;
  canonical_key: string;
  detail: string | null;
  years: number | null;
  source_type: string;
  evidence_ref: string;
  confirmed: boolean;
  removed: boolean;
};

export type CandidateContext = {
  profile_id: string;
  context_version: number;
  content_hash: string;
  evidence: CandidateEvidenceItem[];
  resume_parse_status: string | null;
};
