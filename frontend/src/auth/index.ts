import { ApiError, request } from '../api/request'
import type { AuthIdentity, AuthUser, CodeSent } from '../api/types'

export type { AuthIdentity, AuthUser, CodeSent }
export { normalizeCampusEmail, maskCampusEmail } from './email'
export { resolveReturnTo } from './returnTo'

function isUser(value: unknown): value is AuthUser {
  if (!value || typeof value !== 'object') return false
  const user = value as AuthUser
  return typeof user.id === 'string' && user.id.length > 0
    && typeof user.email === 'string' && user.email.length > 0
    && typeof user.display_name === 'string'
}

function isIdentity(value: unknown): value is AuthIdentity {
  if (!value || typeof value !== 'object') return false
  const identity = value as AuthIdentity
  return isUser(identity.user) && typeof identity.expires_at === 'string' && identity.expires_at.length > 0
}

export function retryAfterSeconds(error: unknown): number | null {
  if (!(error instanceof ApiError) || !error.data || typeof error.data !== 'object') return null
  const seconds = (error.data as { retry_after_seconds?: unknown }).retry_after_seconds
  if (typeof seconds !== 'number' || !Number.isInteger(seconds) || seconds < 0) return null
  return seconds
}

/**
 * Auth calls used by the login form.
 * Identity storage, logout, route guards and 401 handling stay with P3-F2 in this module.
 */
export async function sendEmailCode(email: string, signal?: AbortSignal): Promise<CodeSent> {
  const data = await request<CodeSent>('/api/auth/email-code', {
    method: 'POST',
    credentials: 'same-origin',
    body: JSON.stringify({ email }),
    signal,
  })
  if (!data || typeof data.retry_after_seconds !== 'number' || !Number.isInteger(data.retry_after_seconds) || data.retry_after_seconds < 0) {
    throw new ApiError(0, '服务返回格式不符合接口约定', 'protocol')
  }
  return { retry_after_seconds: data.retry_after_seconds }
}

export async function loginWithCode(email: string, code: string, signal?: AbortSignal): Promise<AuthIdentity> {
  const data = await request<AuthIdentity>('/api/auth/login', {
    method: 'POST',
    credentials: 'same-origin',
    body: JSON.stringify({ email, code }),
    signal,
  })
  if (!isIdentity(data)) throw new ApiError(0, '服务返回格式不符合接口约定', 'protocol')
  return data
}
