
import { beforeEach, expect, test, vi } from 'vitest'

import { ApiError, request } from '../../src/api/request'
import { protectedRequest } from '../../src/auth/protectedRequest'
import {
  acceptVerifiedLogin,
  useAuth,
} from '../../src/auth/useAuth'

import type { AuthIdentity } from '../../src/api/types'

// 只模拟底层 HTTP 请求，保留 ApiError 原始实现
vi.mock('../../src/api/request', async (importOriginal) => {
  const actual =
    await importOriginal<typeof import('../../src/api/request')>()

  return {
    ...actual,
    request: vi.fn(),
  }
})

const accountA: AuthIdentity = {
  user: {
    id: 'account-a',
    email: 'accounta@stu.pku.edu.cn',
    display_name: '账号A',
  },
  expires_at: '2030-01-01T00:00:00Z',
}

const accountB: AuthIdentity = {
  user: {
    id: 'account-b',
    email: 'accountb@stu.pku.edu.cn',
    display_name: '账号B',
  },
  expires_at: '2030-01-01T00:00:00Z',
}

beforeEach(() => {
  vi.resetAllMocks()
  acceptVerifiedLogin(accountA)
})

test('正常请求可以成功，并使用同源凭证', async () => {
  vi.mocked(request).mockResolvedValueOnce({
    answer: '正常结果',
  })

  const result = await protectedRequest<{ answer: string }>(
    '/api/chat',
    { method: 'POST' },
  )

  expect(result.answer).toBe('正常结果')

  expect(request).toHaveBeenCalledWith(
    '/api/chat',
    expect.objectContaining({
      method: 'POST',
      credentials: 'same-origin',
    }),
  )
})

test('当前账号的业务 401 应清除登录身份', async () => {
  vi.mocked(request).mockRejectedValueOnce(
    new ApiError(401, '登录已失效', 'http'),
  )

  await expect(
    protectedRequest('/api/chat'),
  ).rejects.toMatchObject({
    status: 401,
  })

  expect(useAuth().status.value).toBe('guest')
  expect(useAuth().user.value).toBeNull()
})

test.each([403, 410, 429, 503])(
  'HTTP %i 不应该直接清除登录身份',
  async (statusCode) => {
    vi.mocked(request).mockRejectedValueOnce(
      new ApiError(statusCode, '业务请求失败', 'http'),
    )

    await expect(
      protectedRequest('/api/chat'),
    ).rejects.toMatchObject({
      status: statusCode,
    })

    expect(useAuth().status.value).toBe('authenticated')
    expect(useAuth().user.value?.id).toBe('account-a')
  },
)

test('旧账号迟到的 401 不能清除新账号', async () => {
  let rejectOldRequest!: (error: unknown) => void

  vi.mocked(request).mockImplementationOnce(
    () => new Promise((_resolve, reject) => {
      rejectOldRequest = reject
    }),
  )

  // A 发起请求
  const oldRequest = protectedRequest('/api/chat')

  // 在 A 的请求完成之前，登录 B
  acceptVerifiedLogin(accountB)

  // A 的请求现在才返回 401
  rejectOldRequest(
    new ApiError(401, '旧账号登录失效', 'http'),
  )

  await expect(oldRequest).rejects.toMatchObject({
    status: 401,
  })

  // B 的身份必须保留
  expect(useAuth().status.value).toBe('authenticated')
  expect(useAuth().user.value?.id).toBe('account-b')
})

test('旧账号迟到的成功结果也必须被丢弃', async () => {
  let resolveOldRequest!: (value: {
    answer: string
  }) => void

  vi.mocked(request).mockImplementationOnce(
    () => new Promise((resolve) => {
      resolveOldRequest = resolve
    }),
  )

  // A 发起请求
  const oldRequest = protectedRequest<{
    answer: string
  }>('/api/chat')

  // 等待过程中换成 B
  acceptVerifiedLogin(accountB)

  // A 的旧请求现在才成功
  resolveOldRequest({
    answer: '账号A的私有聊天结果',
  })

  // 不能把 A 的结果交给 B 的界面
  await expect(oldRequest).rejects.toMatchObject({
    name: 'AbortError',
  })

  expect(useAuth().user.value?.id).toBe('account-b')
})

test('游客不能发起受保护业务请求', async () => {
  vi.mocked(request).mockRejectedValueOnce(
    new ApiError(401, '登录已失效', 'http'),
  )

  await expect(
    protectedRequest('/api/chat'),
  ).rejects.toMatchObject({
    status: 401,
  })

  expect(useAuth().status.value).toBe('guest')

  vi.mocked(request).mockClear()

  await expect(
    protectedRequest('/api/chat'),
  ).rejects.toMatchObject({
    kind: 'business',
  })

  // 第二次调用被前端拦截，不会重复发送 HTTP 请求
  expect(request).not.toHaveBeenCalled()
})
