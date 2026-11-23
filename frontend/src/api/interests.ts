import { protectedRequest } from '../auth/protectedRequest'
import { ApiError, type RequestOptions } from './request'

interface InterestProfile {
  tags: string[]
}

const path = '/api/me/interests'

async function requestProfile(options: RequestOptions): Promise<InterestProfile> {
  const profile = await protectedRequest<InterestProfile>(path, options)
  if (!Array.isArray(profile?.tags) || !profile.tags.every(tag => typeof tag === 'string')) {
    throw new ApiError(0, '兴趣接口返回格式异常，请稍后重试', 'protocol')
  }
  return profile
}

export function requestInterests(signal?: AbortSignal): Promise<InterestProfile> {
  return requestProfile({ signal })
}

export function saveInterests(tags: string[], signal?: AbortSignal): Promise<InterestProfile> {
  return requestProfile({
    method: 'PUT',
    body: JSON.stringify({ tags }),
    signal,
  })
}
