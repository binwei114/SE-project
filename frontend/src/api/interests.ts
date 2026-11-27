import { protectedRequest } from '../auth/protectedRequest'
import { ApiError, type RequestOptions } from './request'

interface InterestProfile {
  tags: string[]
  etag: string | null
}

const path = '/api/me/interests'

async function requestProfile(options: RequestOptions): Promise<InterestProfile> {
  let etag: string | null = null
  const profile = await protectedRequest<{ tags: string[] }>(path, {
    ...options,
    onHeaders: headers => { etag = headers.get('ETag') },
  })
  if (!Array.isArray(profile?.tags) || !profile.tags.every(tag => typeof tag === 'string')) {
    throw new ApiError(0, '兴趣接口返回格式异常，请稍后重试', 'protocol')
  }
  return { tags: profile.tags, etag }
}

export function requestInterests(signal?: AbortSignal): Promise<InterestProfile> {
  return requestProfile({ signal })
}

export function saveInterests(tags: string[], signal?: AbortSignal, etag?: string): Promise<InterestProfile> {
  return requestProfile({
    method: 'PUT',
    headers: etag ? { 'If-Match': etag } : undefined,
    body: JSON.stringify({ tags }),
    signal,
  })
}
