export type ChatScope = "all" | "resume_insights" | "github" | "papers";

export interface ChatHistoryMessage {
  role: "user" | "assistant";
  content: string;
}

export interface LinksSchema {
  github_url?: string | null;
  linkedin_url?: string | null;
  website_url?: string | null;
  email?: string | null;
}

export interface SkillGroup {
  domain: string;
  skills: string[];
}

export interface ExperienceItem {
  company: string;
  role: string;
  period: string;
  location?: string | null;
  highlights: string[];
  technologies: string[];
}

export interface ProjectItem {
  name: string;
  tagline: string;
  period?: string | null;
  repo_url?: string | null;
  live_url?: string | null;
  highlights: string[];
  technologies: string[];
}

export interface EducationItem {
  institution: string;
  degree: string;
  period: string;
  details: string[];
}

export interface CandidatePortfolioSchema {
  full_name: string;
  headline: string;
  summary: string;
  location?: string | null;
  links: LinksSchema;
  skill_groups: SkillGroup[];
  experience: ExperienceItem[];
  projects: ProjectItem[];
  education: EducationItem[];
  publications_or_achievements: string[];
}

export interface PublicDocumentItem {
  id: string;
  source_type: string;
  title: string;
  linked_project_name?: string | null;
  github_repo?: string | null;
  source_url?: string | null;
  download_url?: string | null;
}

export interface PublicPortfolioResponse {
  slug: string;
  github_username: string;
  profile_json: Partial<CandidatePortfolioSchema>;
  documents: PublicDocumentItem[];
  starter_prompts: string[];
}

export interface CitationInfo {
  chunk_id: string;
  document_id: string;
  source_type: string;
  section_label: string;
  page_number?: number | null;
  excerpt: string;
  source_url?: string | null;
}

export interface ChatDoneEvent {
  latency_ms: number;
  cache_hit: boolean;
  answered: boolean;
}

export interface CitationRef {
  chunk_id: string;
  section_label: string;
  page_number?: number | null;
  source_url?: string | null;
  excerpt: string;
}

export interface RequirementEvidence {
  requirement: string;
  verdict: "strong" | "partial";
  explanation: string;
  citations: CitationRef[];
}

export interface MissingGap {
  requirement: string;
  reason_missing: string;
}

export interface InterviewQuestion {
  question: string;
  anchored_project_or_paper: string;
  what_to_listen_for: string;
  citations: CitationRef[];
}

export interface JDFitResponse {
  role_title: string;
  overall_summary: string;
  strong_evidence: RequirementEvidence[];
  partial_evidence: RequirementEvidence[];
  missing_gaps: MissingGap[];
  interview_questions: InterviewQuestion[];
  markdown_export: string;
}

export interface CandidateMeResponse {
  candidate_id: string;
  github_id: string;
  github_username: string;
  email?: string | null;
  slug: string;
  is_published: boolean;
  profile_json: Partial<CandidatePortfolioSchema>;
  index_version: number;
  document_counts: Record<string, number>;
}

export interface InjectionFlag {
  type: string;
  rule?: string;
  excerpt?: string;
  detail?: string;
  page_number?: number;
  file_path?: string;
  count?: number;
}

export interface DocumentResponse {
  id: string;
  source_type: string;
  title: string;
  s3_key?: string | null;
  source_url?: string | null;
  linked_project_name?: string | null;
  github_repo?: string | null;
  github_commit_sha?: string | null;
  status: "queued" | "parsing" | "indexed" | "failed" | string;
  injection_flags: InjectionFlag[];
  error_message?: string | null;
  created_at: string;
  updated_at: string;
}

export interface GitHubRepoItem {
  full_name: string;
  name: string;
  description?: string | null;
  html_url: string;
  default_branch: string;
  private: boolean;
  updated_at?: string | null;
}

export interface CareerInsightResponse {
  id: string;
  document_id?: string | null;
  category: string;
  question_prompt: string;
  answer_text: string;
  updated_at: string;
}

export interface CandidateAnalyticsResponse {
  profile_views: number;
  total_chat_queries: number;
  refusal_count: number;
  jd_analyses: number;
  cache_hit_rate: number;
  p50_latency_ms?: number | null;
  p95_latency_ms?: number | null;
  top_queries: { query_text: string; count: number; answered_count: number }[];
  unanswered_queries: { query_text: string; count: number; last_seen: string }[];
}
