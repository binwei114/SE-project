import { beforeEach, expect, test, vi } from 'vitest'
import type { AuthIdentity } from '../../src/api/types'

vi.mock('../../src/auth/index', () => ({
  getCurrentIdentity: vi.fn(),
  logoutCurrentSession: vi.fn(),
}))

import { getCurrentIdentity } from '../../src/auth/index'

import {
  acceptVerifiedLogin,
  initializeAuth,
} from '../../src/auth/useAuth'

import {
  displayNameOf,
  initialOf,
  maskEmail,
  useAccountDisplay,
} from '../../src/auth/accountDisplay'

const mockGetIdentity = vi.mocked(getCurrentIdentity)

const identity: AuthIdentity = {
  user: {
    id: 'user-2978',
    email: '2400012978@stu.pku.edu.cn',
    display_name: '北大用户2978',
  },
  expires_at: '2026-11-20T03:43:16Z',
}

beforeEach(async () => {
  vi.resetAllMocks()
  mockGetIdentity.mockRejectedValue(
    Object.assign(new Error('unauthorized'), { status: 401 }),
  )
  await initializeAuth()
})

test('有 display_name 时优先展示 display_name', () => {
  expect(displayNameOf(identity.user)).toBe('北大用户2978')
})

test('display_name 为空白时回退到邮箱', () => {
  expect(
    displayNameOf({ display_name: '   ', email: '2400012978@stu.pku.edu.cn' }),
  ).toBe('2400012978@stu.pku.edu.cn')
})

test('没有用户时展示空字符串', () => {
  expect(displayNameOf(null)).toBe('')
})

test('首字母取显示名首字符并大写', () => {
  expect(initialOf('北大用户2978')).toBe('北')
  expect(initialOf('jimmy')).toBe('J')
})

test('显示名为空时首字母用占位符', () => {
  expect(initialOf('')).toBe('?')
})

test('邮箱脱敏保留首字符与末两位', () => {
  expect(maskEmail('2400012978@stu.pku.edu.cn')).toBe('2***78@stu.pku.edu.cn')
})

test('邮箱过短时只保留首字符', () => {
  expect(maskEmail('ab@pku.edu.cn')).toBe('a***@pku.edu.cn')
})

test('没有邮箱时脱敏结果为空', () => {
  expect(maskEmail('')).toBe('')
  expect(maskEmail(null)).toBe('')
})

test('已登录时组合式函数给出显示名、首字母与脱敏邮箱', () => {
  acceptVerifiedLogin(identity)

  const display = useAccountDisplay()

  expect(display.isAuthenticated.value).toBe(true)
  expect(display.name.value).toBe('北大用户2978')
  expect(display.initial.value).toBe('北')
  expect(display.maskedEmail.value).toBe('2***78@stu.pku.edu.cn')
})

test('游客状态下不展示任何账号信息', async () => {
  await initializeAuth()

  const display = useAccountDisplay()

  expect(display.isAuthenticated.value).toBe(false)
  expect(display.name.value).toBe('')
  expect(display.initial.value).toBe('?')
  expect(display.maskedEmail.value).toBe('')
})
