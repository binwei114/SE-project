import { protectedRequest } from '../auth/protectedRequest'
import { ApiError } from './request'
import type { AuthUser } from './types'

function isAuthUser(value: unknown): value is AuthUser {
  if (!value || typeof value !== 'object') return false
  const user = value as AuthUser
  return typeof user.id === 'string' && user.id.length > 0
    && typeof user.email === 'string' && user.email.length > 0
    && typeof user.display_name === 'string'
}

/** 修改当前登录用户的显示名；401 由 protectedRequest 沿用既有认证失效处理。 */
export async function updateDisplayName(
  displayName: string,
  signal?: AbortSignal,
): Promise<AuthUser> {
  const data = await protectedRequest<AuthUser>('/api/me', {
    method: 'PATCH',
    body: JSON.stringify({ display_name: displayName }),
    signal,
  })
  if (!isAuthUser(data)) {
    throw new ApiError(0, '显示名接口返回格式不符合约定', 'protocol')
  }
  return data
}
