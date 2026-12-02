import { protectedRequest } from '../auth/protectedRequest'
import type { MentorSubmission, OwnSubmission, Page, ResubmitResult } from './types'

export function fetchMySubmissions(page = 1, pageSize = 20, signal?: AbortSignal): Promise<Page<OwnSubmission>> {
  const params = new URLSearchParams({ page: String(page), page_size: String(pageSize) })
  return protectedRequest(`/api/me/submissions?${params}`, { signal })
}

export function fetchMySubmission(id: number, signal?: AbortSignal): Promise<OwnSubmission> {
  return protectedRequest(`/api/me/submissions/${id}`, { signal })
}

export function resubmitMySubmission(id: number, input: MentorSubmission, expectedUpdatedAt: string, signal?: AbortSignal): Promise<ResubmitResult> {
  return protectedRequest(`/api/me/submissions/${id}/resubmit`, {
    method: 'POST',
    body: JSON.stringify({ ...input, expected_updated_at: expectedUpdatedAt }),
    signal,
  })
}
