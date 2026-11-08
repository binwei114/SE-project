import { request } from './request'
export { ApiError } from './request'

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
  status: 'pending' | 'approved' | 'rejected' | 'withdrawn'
  created_by: string
  created_at: string
  updated_at: string
  source_url?: string
}
export interface MentorListResult { items: MentorDto[]; total: number; page: number; page_size: number }
export interface MentorListQuery {
  page?: number
  pageSize?: number
  college?: string
  researchDirection?: string | string[]
  tag?: string | string[]
}
export interface SubmissionResult { id: number; status: 'pending'; message: string }

export function fetchMentors(options: MentorListQuery = {}, signal?: AbortSignal): Promise<MentorListResult> {
  const params = new URLSearchParams({ page: String(options.page ?? 1), page_size: String(options.pageSize ?? 20) })
  if (options.college) params.set('college', options.college)
  for (const [key, values] of [['research_direction', options.researchDirection], ['tag', options.tag]] as const) {
    for (const value of typeof values === 'string' ? [values] : values ?? []) params.append(key, value)
  }
  return request(`/api/mentors?${params}`, { signal })
}
export function fetchMentor(id: string | number, signal?: AbortSignal): Promise<MentorDto> {
  return request(`/api/mentors/${encodeURIComponent(id)}`, { signal })
}
export function submitMentor(input: MentorSubmission): Promise<SubmissionResult> {
  return request('/api/mentors', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(input),
  })
}
