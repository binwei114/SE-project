
import {
  beforeEach,
  expect,
  test,
  vi,
} from 'vitest'

import { ApiError } from '../../src/api/request'
import type { AuthIdentity } from '../../src/api/types'
import { getCurrentIdentity } from '../../src/auth/index'
import {
  acceptVerifiedLogin,
  revalidateAuth,
  useAuth,
} from '../../src/auth/useAuth'

vi.mock('../../src/auth/index', () => ({
  getCurrentIdentity: vi.fn(),
  logoutCurrentSession: vi.fn(),
}))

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

beforeEach(() => {
  vi.resetAllMocks()
  acceptVerifiedLogin(accountA)
})

test('重新确认是同一账号时不改变身份轮次', async () => {
  const previousRound = useAuth().authRound.value

  vi.mocked(getCurrentIdentity).mockResolvedValueOnce({
    ...accountA,
    expires_at: '2099-02-01T00:00:00Z',
  })

  await revalidateAuth()

  expect(useAuth().status.value).toBe('authenticated')
  expect(useAuth().user.value?.id).toBe('account-a')
  expect(useAuth().authRound.value).toBe(previousRound)
})

test('服务器确认切换账号时更新身份轮次', async () => {
  const previousRound = useAuth().authRound.value

  vi.mocked(getCurrentIdentity).mockResolvedValueOnce(
    accountB,
  )

  await revalidateAuth()

  expect(useAuth().status.value).toBe('authenticated')
  expect(useAuth().user.value?.id).toBe('account-b')
  expect(useAuth().authRound.value).toBe(
    previousRound + 1,
  )
})

test('服务器返回 401 时清除当前身份', async () => {
  vi.mocked(getCurrentIdentity).mockRejectedValueOnce(
    new ApiError(401, '登录已失效', 'http'),
  )

  await revalidateAuth()

  expect(useAuth().status.value).toBe('guest')
  expect(useAuth().user.value).toBeNull()
})

test('服务器返回 503 时不伪装成游客', async () => {
  vi.mocked(getCurrentIdentity).mockRejectedValueOnce(
    new ApiError(503, '服务不可用', 'http'),
  )

  await revalidateAuth()

  expect(useAuth().status.value).toBe('unavailable')
  expect(useAuth().errorMessage.value).not.toBe('')
})

test('重新验证过程中本地切换账号，旧查询不能覆盖新账号', async () => {
  let resolveOld!: (value: AuthIdentity) => void

  vi.mocked(getCurrentIdentity).mockImplementationOnce(
    () => new Promise<AuthIdentity>((resolve) => {
      resolveOld = resolve
    }),
  )

  const pending = revalidateAuth()

  await vi.waitFor(() => {
    expect(getCurrentIdentity).toHaveBeenCalledTimes(1)
  })

  // 查询 A 尚未完成，此时本地接管 B
  acceptVerifiedLogin(accountB)

  // 迟到的旧身份查询返回 A
  resolveOld(accountA)

  await pending

  expect(useAuth().status.value).toBe('authenticated')
  expect(useAuth().user.value?.id).toBe('account-b')
})
