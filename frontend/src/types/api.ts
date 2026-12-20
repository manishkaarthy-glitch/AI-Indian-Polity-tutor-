export interface User {
  id: string;
  email: string;
  full_name: string;
  role: "admin" | "student";
  is_active: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface SourceReference {
  document_id?: string | null;
  version_id?: string | null;
  chunk_id?: string | null;
  book_name: string;
  edition?: string | null;
  chapter_name?: string | null;
  page_number?: number | null;
  excerpt?: string | null;
  relevance_score?: number | null;
}

export interface PYQOption {
  option_label: string;
  option_text: string;
  option_order: number;
}

export interface PYQSummary {
  id: string;
  exam_name: string;
  exam_stage: string;
  exam_year: number;
  question_number: string;
  question_text: string;
  options: PYQOption[];
  correct_option?: string | null;
  answer_display: string;
  explanation?: string | null;
  subject: string;
  topic: string;
  subtopic?: string | null;
  source_document?: string | null;
  original_page_number?: number | null;
  verification_status: string;
  is_authentic_pyq: boolean;
  relevance_score?: number | null;
}

export interface ChatSession {
  id: string;
  client_id: string;
  title: string;
  subject_filter?: string | null;
  created_at: string;
  updated_at: string;
}

export interface ExternalPYQTopic {
  slug: string;
  title: string;
  url: string;
  question_count: number;
  source_name: string;
  relevance_score: number;
  note: string;
}

export interface MessageFeedback {
  message_id: string;
  rating: "up" | "down";
  comment?: string | null;
  created_at: string;
  updated_at: string;
}

export interface ObservabilitySummary {
  total_queries: number;
  total_responses: number;
  thumbs_up_count: number;
  thumbs_down_count: number;
  satisfaction_rate: number;
  mistake_reports_count: number;
}

export interface ObservabilityLogItem {
  message_id: string;
  session_id: string;
  client_id: string;
  user_query?: string | null;
  assistant_response: string;
  is_grounded: boolean;
  source_count: number;
  retrieval_scores: Array<Record<string, unknown>>;
  rating?: "up" | "down" | null;
  comment?: string | null;
  feedback_updated_at?: string | null;
  created_at: string;
}

export interface ObservabilityLogsResponse {
  total: number;
  items: ObservabilityLogItem[];
}

export interface ChatMessage {
  id: string;
  session_id: string;
  role: "user" | "assistant";
  content: string;
  source_references: SourceReference[];
  related_pyqs: PYQSummary[];
  external_pyq_topics?: ExternalPYQTopic[];
  pyq_notice?: string | null;
  is_grounded: boolean;
  feedback?: MessageFeedback | null;
  created_at: string;
}

export interface ChatAskResponse {
  session: ChatSession;
  user_message: ChatMessage;
  assistant_message: ChatMessage;
}

export interface DocumentVersion {
  id: string;
  document_id: string;
  version_label: string;
  file_name: string;
  file_size_bytes: number;
  page_count: number;
  chunk_count: number;
  status: "pending" | "processing" | "indexed" | "failed";
  error_message?: string | null;
  is_active: boolean;
  created_at: string;
  indexed_at?: string | null;
}

export interface DocumentItem {
  id: string;
  title: string;
  author: string;
  subject: string;
  description?: string | null;
  active_version_id?: string | null;
  active_version?: DocumentVersion | null;
  versions: DocumentVersion[];
  created_at: string;
  updated_at: string;
}

export interface AdminStats {
  total_documents: number;
  indexed_documents: number;
  processing_documents: number;
  failed_documents: number;
  total_active_chunks: number;
  total_pyq_papers: number;
  total_pyq_questions: number;
  verified_pyq_questions: number;
  flagged_pyq_questions: number;
}

export interface QuestionPaper {
  id: string;
  title: string;
  exam_name: string;
  exam_stage: string;
  exam_year: number;
  file_name: string;
  file_size_bytes: number;
  page_count: number;
  total_questions: number;
  verified_questions: number;
  flagged_questions: number;
  status: "pending" | "processing" | "indexed" | "failed";
  error_message?: string | null;
  created_at: string;
  indexed_at?: string | null;
}

export interface PYQQuestionDetail {
  id: string;
  question_paper_id: string;
  exam_name: string;
  exam_stage: string;
  exam_year: number;
  question_number: string;
  question_text: string;
  verification_status: "verified" | "unverified" | "needs_review" | "conflict";
  review_notes?: string | null;
  is_authentic_pyq: boolean;
  options: PYQOption[];
  correct_option?: string | null;
  answer_display: string;
  explanation?: string | null;
  answer_source?: string | null;
  is_answer_verified: boolean;
  has_conflict: boolean;
  conflict_details?: string | null;
  subject: string;
  topic: string;
  subtopic?: string | null;
  is_topic_verified: boolean;
  source_document_name?: string | null;
  original_page_number?: number | null;
  created_at: string;
  updated_at: string;
}

export interface PracticeFilterOptions {
  exams: string[];
  years: number[];
  subjects: string[];
  topics: string[];
  total_questions: number;
}

export interface PracticeQuestionItem {
  question_id: string;
  question_order: number;
  exam_name: string;
  exam_stage: string;
  exam_year: number;
  question_number: string;
  question_text: string;
  options: PYQOption[];
  subject: string;
  topic: string;
  subtopic?: string | null;
  is_authentic_pyq: boolean;
  verification_status: string;
  source_document_name?: string | null;
  original_page_number?: number | null;
  selected_option?: string | null;
  is_correct?: boolean | null;
  correct_option?: string | null;
  answer_display?: string | null;
  explanation?: string | null;
}

export interface TestAttempt {
  id: string;
  client_id: string;
  mode: "single_practice" | "multi_test";
  title: string;
  filter_criteria: Record<string, unknown>;
  total_questions: number;
  answered_count: number;
  correct_count: number;
  score_percentage: number;
  status: "in_progress" | "completed";
  started_at: string;
  completed_at?: string | null;
  questions: PracticeQuestionItem[];
}

export interface SubmitAnswerResponse {
  attempt_id: string;
  question_id: string;
  selected_option: string;
  is_correct?: boolean | null;
  correct_option?: string | null;
  answer_display: string;
  explanation?: string | null;
  answered_count: number;
  correct_count: number;
  score_percentage: number;
}

export interface KeywordHit {
  chunk_id: string;
  document_id: string;
  version_id: string;
  book_name: string;
  edition: string;
  subject: string;
  chapter_name?: string | null;
  page_start: number;
  page_end: number;
  snippet: string;
  content: string;
  match_score: number;
  matched_terms: string[];
}

export interface KeywordSearchResponse {
  query: string;
  total_hits: number;
  results: KeywordHit[];
}

export interface PageContent {
  book_name: string;
  edition: string;
  subject: string;
  page_number: number;
  chapter_name?: string | null;
  has_content: boolean;
  content: string;
  chunks_count: number;
  notice?: string | null;
  min_page: number;
  max_page: number;
  prev_page?: number | null;
  next_page?: number | null;
}

export interface ChapterSummary {
  chapter_name: string;
  book_name: string;
  edition: string;
  subject: string;
  page_start: number;
  page_end: number;
  chunk_count: number;
}
