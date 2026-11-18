
import { beforeEach, expect, test, vi } from 'vitest'
import { ApiError } from '../../src/api/request'
import type { AuthIdentity } from '../../src/api/types'

vi.mock('../../src/auth/index', () => ({
  getCurrentIdentity: vi.fn(),
}))

import { getCurrentIdentity } from '../../src/auth/index'
import { initializeAuth, useAuth } from '../../src/auth/useAuth'

const mockGetIdentity = vi.mocked(getCurrentIdentity)

const identity: AuthIdentity = {
  user: {
    id: 'user-1',
    email: 'student@stu.pku.edu.cn',
    display_name: '北大用户dent',
  },
  expires_at: '2026-11-19T12:00:00Z',
}

beforeEach(() => {
  vi.resetAllMocks()
})

test('200：成功初始化为已登录状态', async () => {
  mockGetIdentity.mockResolvedValue(identity)

  await initializeAuth()

  const auth = useAuth()

  expect(auth.status.value).toBe('authenticated')
  expect(auth.isAuthenticated.value).toBe(true)
  expect(auth.user.value?.email).toBe(
    'student@stu.pku.edu.cn',
  )
  expect(auth.expiresAt.value).toBe(
    '2026-11-19T12:00:00Z',
  )
})

test('401：没有有效凭证时进入游客状态', async () => {
  mockGetIdentity.mockRejectedValue(
    new ApiError(401, '登录已失效，请重新登录'),
  )

  await initializeAuth()

  const auth = useAuth()

  expect(auth.status.value).toBe('guest')
  expect(auth.isAuthenticated.value).toBe(false)
  expect(auth.user.value).toBeNull()
})

test('503：服务器故障不能伪装为游客', async () => {
  mockGetIdentity.mockRejectedValue(
    new ApiError(503, '服务暂时不可用'),
  )

  await initializeAuth()

  const auth = useAuth()

  expect(auth.status.value).toBe('unavailable')
  expect(auth.user.value).toBeNull()
  expect(auth.errorMessage.value).toContain(
    '无法确认登录状态',
  )
})

test('并发初始化：多个调用只发送一次请求', async () => {
  let finish!: (value: AuthIdentity) => void

  mockGetIdentity.mockImplementation(
    () => new Promise<AuthIdentity>((resolve) => {
      finish = resolve
    }),
  )

  const first = initializeAuth()
  const second = initializeAuth()

  expect(mockGetIdentity).toHaveBeenCalledTimes(1)
  expect(first).toBe(second)

  finish(identity)

  await Promise.all([first, second])

  expect(useAuth().status.value).toBe('authenticated')
})
