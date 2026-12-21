
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { ApiError } from '../../src/api/request'
import type { AuthIdentity } from '../../src/api/types'

vi.mock('../../src/auth/index', () => ({
  getCurrentIdentity: vi.fn(),
  logoutCurrentSession: vi.fn(),
}))

import {
  getCurrentIdentity,
  logoutCurrentSession,
} from '../../src/auth/index'

import {
  acceptVerifiedLogin,
  applyDisplayNameUpdate,
  initializeAuth,
  logoutAuth,
  useAuth,
} from '../../src/auth/useAuth'


const mockGetIdentity = vi.mocked(getCurrentIdentity)
const mockLogout = vi.mocked(logoutCurrentSession)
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
  vi.stubGlobal('navigator', undefined)
})

afterEach(() => {
  vi.unstubAllGlobals()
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

test('登录成功后更新全局身份', () => {
  acceptVerifiedLogin(identity)

  const auth = useAuth()

  expect(auth.status.value).toBe('authenticated')
  expect(auth.isAuthenticated.value).toBe(true)
  expect(auth.user.value?.id).toBe('user-1')
})

test('显示名修改结果只更新同一账号的显示名', () => {
  acceptVerifiedLogin(identity)

  const auth = useAuth()
  const updated = applyDisplayNameUpdate(
    { ...identity.user, display_name: '新显示名' },
    auth.authRound.value,
  )

  expect(updated).toBe(true)
  expect(auth.user.value).toEqual({
    ...identity.user,
    display_name: '新显示名',
  })
  expect(auth.expiresAt.value).toBe(identity.expires_at)
  expect(auth.status.value).toBe('authenticated')
})

test('旧轮次或其他账号的显示名结果不能覆盖当前状态', () => {
  acceptVerifiedLogin(identity)

  const auth = useAuth()

  expect(applyDisplayNameUpdate(
    { ...identity.user, id: 'another-user', display_name: '其他账号' },
    auth.authRound.value,
  )).toBe(false)
  expect(applyDisplayNameUpdate(
    { ...identity.user, display_name: '旧轮次' },
    auth.authRound.value - 1,
  )).toBe(false)

  expect(auth.user.value?.display_name).toBe('北大用户dent')
})

test('迟到的旧 /me 不能覆盖新登录账号', async () => {
  let finishOldRequest!: (value: AuthIdentity) => void

  mockGetIdentity.mockImplementationOnce(
    () => new Promise<AuthIdentity>((resolve) => {
      finishOldRequest = resolve
    }),
  )

  // 模拟旧身份查询还没有返回
  const oldRequest = initializeAuth()

  // 此时用户已经登录了另一个账号
  const newIdentity: AuthIdentity = {
    user: {
      id: 'user-2',
      email: 'another@pku.edu.cn',
      display_name: '北大用户ther',
    },
    expires_at: '2026-11-19T18:00:00Z',
  }

  acceptVerifiedLogin(newIdentity)

  // 旧请求现在才完成
  finishOldRequest(identity)
  await oldRequest

  // 最终身份必须仍然属于新账号
  expect(useAuth().user.value?.id).toBe('user-2')
  expect(useAuth().status.value).toBe('authenticated')
})

test('退出成功后进入游客状态', async () => {
  acceptVerifiedLogin(identity)
  mockLogout.mockResolvedValue(undefined)

  await logoutAuth()

  expect(useAuth().status.value).toBe('guest')
  expect(useAuth().user.value).toBeNull()
  expect(useAuth().isAuthenticated.value).toBe(false)
  expect(mockLogout).toHaveBeenCalledTimes(1)
})

test('退出失败不能伪装成退出成功', async () => {
  acceptVerifiedLogin(identity)

  mockLogout.mockRejectedValueOnce(
    new ApiError(503, '服务器暂时不可用'),
  )

  await expect(logoutAuth()).rejects.toMatchObject({
    status: 503,
  })

  expect(useAuth().status.value).toBe('logout_pending')
  expect(useAuth().user.value).toBeNull()
  expect(useAuth().errorMessage.value).toContain(
    '退出尚未得到服务器确认',
  )

  // 失败后用户可以主动重试
  mockLogout.mockResolvedValueOnce(undefined)

  await logoutAuth()

  expect(useAuth().status.value).toBe('guest')
  expect(mockLogout).toHaveBeenCalledTimes(2)
})

test('连续退出只发送一次请求', async () => {
  acceptVerifiedLogin(identity)

  let finish!: () => void

  const response = new Promise<void>((resolve) => {
    finish = resolve
  })

  mockLogout.mockReturnValueOnce(response)

  const first = logoutAuth()
  const second = logoutAuth()

  try {
    expect(first).toBe(second)

    expect(useAuth().status.value).toBe(
      'logout_pending',
    )

    await vi.waitFor(() => {
      expect(mockLogout).toHaveBeenCalledTimes(1)
    })
  } finally {
    finish()
    await Promise.all([first, second])
  }

  expect(mockLogout).toHaveBeenCalledTimes(1)
  expect(useAuth().status.value).toBe('guest')
})

test('退出后迟到的旧身份查询不能恢复旧账号', async () => {
  acceptVerifiedLogin(identity)

  let finishOldRequest!: (value: AuthIdentity) => void

  mockGetIdentity.mockImplementationOnce(
    () => new Promise<AuthIdentity>((resolve) => {
      finishOldRequest = resolve
    }),
  )

  const oldRequest = initializeAuth()

  mockLogout.mockResolvedValue(undefined)
  await logoutAuth()

  // 模拟退出后，原来的 /me 才返回
  finishOldRequest(identity)
  await oldRequest

  expect(useAuth().status.value).toBe('guest')
  expect(useAuth().user.value).toBeNull()
})

test('退出请求进行中不能接管另一个账号', async () => {
  const accountA: AuthIdentity = {
    user: {
      id: 'account-a',
      email: 'a@stu.pku.edu.cn',
      display_name: '账号A',
    },
    expires_at: '2099-01-01T00:00:00Z',
  }

  const accountB: AuthIdentity = {
    user: {
      id: 'account-b',
      email: 'b@stu.pku.edu.cn',
      display_name: '账号B',
    },
    expires_at: '2099-01-01T00:00:00Z',
  }

  acceptVerifiedLogin(accountA)

  let confirmLogout!: () => void

  const response = new Promise<void>((resolve) => {
    confirmLogout = resolve
  })

  mockLogout.mockReturnValueOnce(response)

  const pending = logoutAuth()

  try {
    expect(useAuth().status.value).toBe(
      'logout_pending',
    )

    await vi.waitFor(() => {
      expect(mockLogout).toHaveBeenCalledTimes(1)
    })

    const accepted = acceptVerifiedLogin(accountB)

    expect(accepted).toBe(false)
    expect(useAuth().user.value).toBeNull()

    expect(useAuth().status.value).toBe(
      'logout_pending',
    )
  } finally {
    confirmLogout()
    await pending
  }

  expect(useAuth().status.value).toBe('guest')
  expect(useAuth().user.value).toBeNull()
  expect(mockLogout).toHaveBeenCalledTimes(1)
})

test('退出失败后仍然不能接管新账号', async () => {
  const accountA = {
    user: {
      id: 'account-a',
      email: 'a@stu.pku.edu.cn',
      display_name: '账号A',
    },
    expires_at: '2099-01-01T00:00:00Z',
  }

  const accountB = {
    user: {
      id: 'account-b',
      email: 'b@stu.pku.edu.cn',
      display_name: '账号B',
    },
    expires_at: '2099-01-01T00:00:00Z',
  }

  acceptVerifiedLogin(accountA)

  mockLogout.mockRejectedValueOnce(
    new ApiError(503, '退出服务不可用', 'http'),
  )

  await expect(logoutAuth()).rejects.toMatchObject({
    status: 503,
  })

  expect(useAuth().status.value).toBe('logout_pending')
  expect(acceptVerifiedLogin(accountB)).toBe(false)

  // 测试结束前模拟退出重试成功
  mockLogout.mockResolvedValueOnce(undefined)
  await logoutAuth()

  expect(useAuth().status.value).toBe('guest')
})
