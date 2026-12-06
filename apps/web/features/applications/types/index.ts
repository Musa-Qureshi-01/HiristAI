export interface ApplicationQuestion {
  id: string;
  field_key: string;
  label: string;
  field_type: string;
  required: boolean;
  options: string[];
  sensitive_category: string | null;
  proposed_answer: string;
  confirmed_answer: string | null;
  answer_source: string;
  evidence_refs: string[];
  confidence: number;
  requires_confirmation: boolean;
  is_confirmed: boolean;
}

export interface ApplicationDocument {
  document_type: string;
  resume_version_id: string | null;
  artifact_id: string | null;
  sha256_digest: string;
}

export interface ApplicationApproval {
  id: string;
  approval_hash: string;
  declarations_accepted: boolean;
  approved_at: string;
  expires_at: string;
  revoked_at: string | null;
}

export interface ApplicationDetail {
  id: string;
  job_id: string;
  job_title: string;
  company_name: string;
  destination_url: string;
  ats_platform: string;
  status: string;
  version_lock: number;
  form_schema_hash: string;
  field_values: Record<string, string>;
  questions: ApplicationQuestion[];
  documents: ApplicationDocument[];
  active_approval: ApplicationApproval | null;
  confirmation_url: string | null;
  confirmation_text: string | null;
  created_at: string;
  updated_at: string;
}

export interface ApplicationListItem {
  id: string;
  job_id: string;
  job_title: string;
  company_name: string;
  ats_platform: string;
  status: string;
  destination_url: string;
  updated_at: string;
}

export interface AnswerBankItem {
  id: string;
  canonical_key: string;
  question_pattern: string;
  answer_text: string;
  consent_reusable: boolean;
  updated_at: string;
}
