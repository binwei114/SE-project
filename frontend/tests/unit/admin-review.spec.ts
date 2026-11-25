import { beforeEach, expect, test, vi } from 'vitest'
import { ApiError, request } from '../../src/api/request'
import {
  approveReview,
  fetchPendingReviews,
  fetchReviewDetail,
  isAdminAuthError,
  isReviewConflictError,
  isReviewUnavailableError,
  isSelfReviewError,
  rejectReview,
} from '../../src/api/review'
import { useAdminReviewToken } from '../../src/auth/useAdminReviewToken'
import {
  acceptVerifiedLogin,
  invalidateAuthFromProtected401,
  useAuth,
} from '../../src/auth/useAuth'
import type { AuthIdentity } from '../../src/api/types'

vi.mock('../../src/api/request', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../../src/api/request')>()
  return {
    ...actual,
    request: vi.fn(),
  }
})

const accountA: AuthIdentity = {
  user: {
    id: 'uuid-a',
    email: 'admina@pku.edu.cn',
    display_name: '管理员A',
  },
  expires_at: '2030-01-01T00:00:00Z',
}

const accountB: AuthIdentity = {
  user: {
    id: 'uuid-b',
    email: 'adminb@pku.edu.cn',
    display_name: '管理员B',
  },
  expires_at: '2030-01-01T00:00:00Z',
}

beforeEach(() => {
  vi.resetAllMocks()
  acceptVerifiedLogin(accountA)
  useAdminReviewToken().clearToken()
})

test('管理员凭证仅保存在内存，且随轮次/锁定/失效清空', () => {
  const adminToken = useAdminReviewToken()

  expect(adminToken.hasToken.value).toBe(false)
  expect(adminToken.setToken('  secret-token-1  ')).toBe(true)
  expect(adminToken.hasToken.value).toBe(true)
  expect(adminToken.token.value).toBe('secret-token-1')

  // 切换到新账号后，旧账号的内存凭证自动失效
  acceptVerifiedLogin(accountB)
  expect(adminToken.hasToken.value).toBe(false)
  expect(adminToken.token.value).toBe('')

  // 重新设置后，401 失效同样立即清空
  expect(adminToken.setToken('secret-token-2')).toBe(true)
  expect(adminToken.hasToken.value).toBe(true)
  invalidateAuthFromProtected401(useAuth().authRound.value)
  expect(adminToken.hasToken.value).toBe(false)

  // 手动锁定清空
  acceptVerifiedLogin(accountA)
  expect(adminToken.setToken('secret-token-3')).toBe(true)
  adminToken.clearToken()
  expect(adminToken.hasToken.value).toBe(false)
})

test('审核 API 正确附带 X-Admin-Token 与 expected_updated_at', async () => {
  vi.mocked(request)
    .mockResolvedValueOnce({ items: [], total: 0, page: 1, page_size: 20 })
    .mockResolvedValueOnce({ item: { id: 14 }, review_records: [] })
    .mockResolvedValueOnce({ id: 14, status: 'approved', embedding_status: 'ready' })
    .mockResolvedValueOnce({ id: 14, status: 'rejected', reason: '缺少来源' })

  await fetchPendingReviews('tok-1', 2, 10)
  expect(request).toHaveBeenNthCalledWith(
    1,
    '/api/review/pending?page=2&page_size=10',
    expect.objectContaining({
      credentials: 'same-origin',
      headers: { 'X-Admin-Token': 'tok-1' },
    }),
  )

  await fetchReviewDetail('tok-1', 14)
  expect(request).toHaveBeenNthCalledWith(
    2,
    '/api/review/14',
    expect.objectContaining({
      credentials: 'same-origin',
      headers: { 'X-Admin-Token': 'tok-1' },
    }),
  )

  await approveReview('tok-1', 14, '2026-11-25T10:00:00Z')
  expect(request).toHaveBeenNthCalledWith(
    3,
    '/api/review/14/approve',
    expect.objectContaining({
      method: 'POST',
      credentials: 'same-origin',
      headers: {
        'Content-Type': 'application/json',
        'X-Admin-Token': 'tok-1',
      },
      body: JSON.stringify({ expected_updated_at: '2026-11-25T10:00:00Z' }),
    }),
  )

  await rejectReview('tok-1', 14, '缺少来源', '2026-11-25T10:00:00Z')
  expect(request).toHaveBeenNthCalledWith(
    4,
    '/api/review/14/reject',
    expect.objectContaining({
      method: 'POST',
      credentials: 'same-origin',
      headers: {
        'Content-Type': 'application/json',
        'X-Admin-Token': 'tok-1',
      },
      body: JSON.stringify({
        reason: '缺少来源',
        expected_updated_at: '2026-11-25T10:00:00Z',
      }),
    }),
  )
})

test('错误语义区分：本人限制 403、凭证无权限 403、状态冲突 409、服务不可用 503', () => {
  const selfErr = new ApiError(403, '不能审核本人提交的资料', 'http')
  const authErr = new ApiError(403, '无审核权限', 'http')
  const conflictErr = new ApiError(409, '当前状态不允许此操作', 'http', 409, { status: 'approved' })
  const unavailableErr = new ApiError(503, '审核服务暂时不可用', 'http')

  expect(isSelfReviewError(selfErr)).toBe(true)
  expect(isAdminAuthError(selfErr)).toBe(false)

  expect(isSelfReviewError(authErr)).toBe(false)
  expect(isAdminAuthError(authErr)).toBe(true)

  expect(isReviewConflictError(conflictErr)).toBe(true)
  expect(isReviewUnavailableError(unavailableErr)).toBe(true)
})
