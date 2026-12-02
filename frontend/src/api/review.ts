import { ApiError } from './request'
import { protectedRequest } from '../auth/protectedRequest'
import type {
  Page,
  ReviewApproveResult,
  ReviewDetailResult,
  ReviewMentorDto,
  ReviewRejectResult,
} from './types'

export type {
  EmbeddingStatus,
  ReviewApproveResult,
  ReviewDecision,
  ReviewDetailResult,
  ReviewMentorDto,
  ReviewRecordDto,
  ReviewRejectResult,
} from './types'

export function fetchPendingReviews(
  adminToken: string,
  page = 1,
  pageSize = 20,
  signal?: AbortSignal,
): Promise<Page<ReviewMentorDto>> {
  const params = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  })
  return protectedRequest<Page<ReviewMentorDto>>(`/api/review/pending?${params}`, {
    headers: { 'X-Admin-Token': adminToken },
    signal,
  })
}

export function fetchReviewDetail(
  adminToken: string,
  mentorId: number,
  signal?: AbortSignal,
): Promise<ReviewDetailResult> {
  return protectedRequest<ReviewDetailResult>(
    `/api/review/${encodeURIComponent(mentorId)}`,
    {
      headers: { 'X-Admin-Token': adminToken },
      signal,
    },
  )
}

export function approveReview(
  adminToken: string,
  mentorId: number,
  expectedUpdatedAt?: string,
  signal?: AbortSignal,
): Promise<ReviewApproveResult> {
  const payload = expectedUpdatedAt ? { expected_updated_at: expectedUpdatedAt } : {}
  return protectedRequest<ReviewApproveResult>(
    `/api/review/${encodeURIComponent(mentorId)}/approve`,
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-Admin-Token': adminToken,
      },
      body: JSON.stringify(payload),
      signal,
    },
  )
}

export function rejectReview(
  adminToken: string,
  mentorId: number,
  reason: string,
  expectedUpdatedAt?: string,
  signal?: AbortSignal,
): Promise<ReviewRejectResult> {
  const payload = expectedUpdatedAt
    ? { reason, expected_updated_at: expectedUpdatedAt }
    : { reason }
  return protectedRequest<ReviewRejectResult>(
    `/api/review/${encodeURIComponent(mentorId)}/reject`,
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-Admin-Token': adminToken,
      },
      body: JSON.stringify(payload),
      signal,
    },
  )
}

/** 仅限本人提交冲突 403，必须先于无权限 403 判断，防止误清管理员内存凭证。 */
export function isSelfReviewError(error: unknown): boolean {
  return error instanceof ApiError && error.status === 403 && error.message.includes('本人')
}

export function isAdminAuthError(error: unknown): boolean {
  return error instanceof ApiError && error.status === 403 && !isSelfReviewError(error)
}

export function isReviewConflictError(error: unknown): boolean {
  return error instanceof ApiError && error.status === 409
}

export function isReviewUnavailableError(error: unknown): boolean {
  return error instanceof ApiError && error.status === 503
}
