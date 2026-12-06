export interface ResumeTemplateItem {
  id: string;
  name: string;
  category: string;
  ats_safe: boolean;
  version: string;
}

export interface ResumeListItem {
  id: string;
  title: string;
  is_master: boolean;
  template_id: string;
  version_lock: number;
  current_version_id: string | null;
  updated_at: string;
}

export interface ResumeVersion {
  id: string;
  resume_id: string;
  version_number: number;
  parent_version_id: string | null;
  candidate_context_version_id: string | null;
  target_job_id: string | null;
  job_content_hash: string | null;
  template_id: string;
  template_version: string;
  content_json: Record<string, any>;
  is_approved: boolean;
  created_at: string;
}

export interface ResumeDetail {
  id: string;
  title: string;
  is_master: boolean;
  locked_sections: string[];
  template_id: string;
  current_version_id: string | null;
  version_lock: number;
  current_version: ResumeVersion | null;
  updated_at: string;
}

export interface SuggestionItem {
  id: string;
  section_key: string;
  item_id: string | null;
  field_path: string;
  before_text: string;
  after_text: string;
  rationale: string;
  evidence_refs: string[];
  status: "pending" | "accepted" | "rejected" | "edited";
  edited_text: string | null;
}

export interface TailoringRun {
  id: string;
  resume_id: string;
  master_resume_version_id: string;
  target_job_id: string;
  status: string;
  prompt_version: string;
  policy_version: string;
  model_used: string | null;
  error_message: string | null;
  suggestions: SuggestionItem[];
  created_at: string;
  completed_at: string | null;
}

export interface AssessmentResult {
  id: string;
  resume_version_id: string;
  target_job_id: string | null;
  policy_version: string;
  keyword_coverage: number | null;
  skills_coverage: number | null;
  title_match: number | null;
  section_completeness: number | null;
  date_consistency: number | null;
  overall_alignment: number;
  parseability_score: number | null;
  readability_issues: string[];
  matched_keywords: string[];
  missing_keywords: string[];
  created_at: string;
}

export interface DocumentArtifact {
  id: string;
  document_type: string;
  version_id: string;
  format: "pdf" | "docx";
  sha256_digest: string;
  size_bytes: number;
  docling_verified: boolean;
  docling_text_ratio: number | null;
  created_at: string;
}

export interface CoverLetter {
  id: string;
  title: string;
  target_job_id: string | null;
  resume_id: string | null;
  tone: string;
  recipient_name: string;
  recipient_company: string;
  body_text: string;
  evidence_refs: string[];
  version_number: number;
  is_approved: boolean;
  updated_at: string;
}
