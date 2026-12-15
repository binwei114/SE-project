// API v1.2: docs/spec/api.md. Wire fields retain the backend's snake_case names.
export interface Envelope<T> { code: number; message: string; data: T }
export interface Page<T> { items: T[]; total: number; page: number; page_size: number }
export type MentorStatus = 'pending' | 'approved' | 'rejected' | 'withdrawn'
export interface MentorPaper { title: string; url: string }
export interface MentorSubmission {
  name: string
  title: string
  college: string
  research_directions: string[]
  major?: string
  topics?: string[]
  description?: string
  homepage_url?: string
  papers?: MentorPaper[]
  tags?: string[]
  source_url?: string
}
export interface MentorDto extends Required<Omit<MentorSubmission, 'source_url'>> {
  id: number
  status: MentorStatus
  created_by: string
  created_at: string
  updated_at: string
  source_url?: string
}
export type MentorListResult = Page<MentorDto>
export interface SubmissionResult { id: number; status: 'pending'; message: string }
export interface OwnSubmission extends Omit<MentorDto, 'homepage_url' | 'source_url'> {
  homepage_url: string | null
  source_url: string | null
  embedding_status: EmbeddingStatus
  latest_rejection_reason: string | null
}
export interface ResubmitResult { id: number; status: 'pending'; updated_at: string }
export interface FavoriteState { mentor_id: number; is_favorite: boolean }
export interface ChatRequest { message: string; session_id?: string }
export interface ChatReference {
  mentor_id: number
  mentor_name: string
  field: 'research_directions' | 'topics' | 'description' | 'tags' | 'papers'
  snippet: string
  url: string
  reason: string
}
export type ReplySelectionMode = 'single' | 'multiple'

export interface ChatInteractionFields {
  suggested_replies?: string[]
  reply_selection_mode?: ReplySelectionMode
}

export type AnswerBasis =
  | 'knowledge_base'
  | 'general'
  | 'mixed'
  | 'clarification'

export interface ReplyMetadata extends ChatInteractionFields {
  answer_basis?: AnswerBasis
}

export interface ChatResponse extends ReplyMetadata {
  session_id: string
  reply: string
  references: ChatReference[]
  no_relevant_info: boolean
  interest_suggestions?: string[]
}
export interface AuthUser { id: string; email: string; display_name: string }
export interface AuthIdentity { user: AuthUser; expires_at: string }
export interface CodeSent { retry_after_seconds: number }

export type EmbeddingStatus = 'not_applicable' | 'pending' | 'ready' | 'failed'
export type ReviewDecision = 'submit' | 'approve' | 'reject' | 'withdraw' | 'restore' | 'resubmit'
export interface ReviewMentorDto extends MentorDto {
  embedding_status: EmbeddingStatus
}
export interface ReviewRecordDto {
  id: number
  mentor_id: number
  decision: ReviewDecision | string
  reason: string
  reviewer: string
  previous_status: MentorStatus | null
  new_status: MentorStatus
  created_at: string
}
export interface ReviewDetailResult {
  item: ReviewMentorDto
  review_records: ReviewRecordDto[]
}
export interface ReviewApproveResult {
  id: number
  status: MentorStatus
  embedding_status: EmbeddingStatus
}
export interface ReviewRejectResult {
  id: number
  status: MentorStatus
  reason: string
}
