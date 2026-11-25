
import {
  afterEach,
  beforeEach,
  expect,
  test,
  vi,
} from 'vitest'

import {
  effectScope,
  reactive,
  type EffectScope,
} from 'vue'

import { ApiError } from '../../src/api/request'
import type { AuthIdentity } from '../../src/api/types'

import {
  acceptVerifiedLogin,
  invalidateAuthFromProtected401,
  revalidateAuth,
  useAuth,
} from '../../src/auth/useAuth'

import {
  useAuthNavigation,
} from '../../src/auth/useAuthNavigation'

// ========================================
// 1. 模拟认证服务器及聊天清理
// ========================================

const mocks = vi.hoisted(() => ({
  getIdentity: vi.fn(),
  resetChat: vi.fn(),
}))

vi.mock('../../src/auth/index', () => ({
  getCurrentIdentity: mocks.getIdentity,
  logoutCurrentSession: vi.fn(),
}))

vi.mock(
  '../../src/composables/useChatSession',
  () => ({
    useChatSession: () => ({
      startNew: mocks.resetChat,
    }),
  }),
)

// ========================================
// 2. 准备两个不同账号
// ========================================

const accountA: AuthIdentity = {
  user: {
    id: 'account-a',
    email: 'a@stu.pku.edu.cn',
    display_name: '账号 A',
  },
  expires_at: '2099-01-01T00:00:00Z',
}

const accountB: AuthIdentity = {
  user: {
    id: 'account-b',
    email: 'b@stu.pku.edu.cn',
    display_name: '账号 B',
  },
  expires_at: '2099-01-01T00:00:00Z',
}

const scopes: EffectScope[] = []

// ========================================
// 3. 创建真实路由状态协调器
// ========================================

function createProtectedNavigation() {
  const scope = effectScope()
  scopes.push(scope)

  const auth = useAuth()

  const route = reactive({
    name: 'submit',
    fullPath: '/submit',
    meta: {
      requiresAuth: true,
    },
    query: {},
  })

  const replace = vi.fn(
    async (_destination: unknown) => {},
  )

  const navigation = scope.run(() =>
    useAuthNavigation(
      route,
      { replace },
      auth,
    ),
  )

  if (!navigation) {
    throw new Error('无法创建路由状态协调器')
  }

  return {
    auth,
    replace,
    ...navigation,
  }
}

// ========================================
// 4. 每个测试前重置状态
// ========================================

beforeEach(() => {
  vi.resetAllMocks()

  // 默认用户已经登录账号 A
  acceptVerifiedLogin(accountA)

  // 不统计测试准备阶段的数据清理
  mocks.resetChat.mockClear()
})

afterEach(() => {
  for (const scope of scopes) {
    scope.stop()
  }

  scopes.length = 0
})

// ========================================
// 测试 1：503 不应销毁已登录用户身份
// ========================================

test('已有登录身份遇到 503 时保留页面和身份轮次', async () => {
  const navigation = createProtectedNavigation()

  const originalRound =
    navigation.auth.authRound.value

  const originalKey =
    navigation.routeViewKey.value

  mocks.getIdentity.mockRejectedValueOnce(
    new ApiError(
      503,
      '认证服务暂时不可用',
      'http',
    ),
  )

  await revalidateAuth()

  expect(navigation.auth.status.value).toBe(
    'unavailable',
  )

  // 本地保留原账号，用于服务器恢复后比对
  expect(navigation.auth.user.value?.id).toBe(
    'account-a',
  )

  // 临时故障不增加身份轮次
  expect(navigation.auth.authRound.value).toBe(
    originalRound,
  )

  // 路由组件仍允许保留实例
  expect(navigation.canRenderRoute.value).toBe(true)

  expect(navigation.routeViewKey.value).toBe(
    originalKey,
  )

  // 不跳转到身份恢复页
  expect(navigation.replace).not.toHaveBeenCalled()

  // 不清理聊天
  expect(mocks.resetChat).not.toHaveBeenCalled()
})

// ========================================
// 测试 2：503 恢复后仍是同一账号
// ========================================

test('503 恢复后仍为同一账号时保留原页面', async () => {
  const navigation = createProtectedNavigation()

  const originalKey =
    navigation.routeViewKey.value

  // 第一次查询：认证服务不可用
  mocks.getIdentity.mockRejectedValueOnce(
    new ApiError(503, '服务故障', 'http'),
  )

  await revalidateAuth()

  expect(navigation.auth.status.value).toBe(
    'unavailable',
  )

  // 第二次查询：服务器恢复，仍是账号 A
  mocks.getIdentity.mockResolvedValueOnce(accountA)

  await revalidateAuth()

  expect(navigation.auth.status.value).toBe(
    'authenticated',
  )

  expect(navigation.auth.user.value?.id).toBe(
    'account-a',
  )

  // key 不变，因此页面无需因身份变化而重建
  expect(navigation.routeViewKey.value).toBe(
    originalKey,
  )

  expect(mocks.resetChat).not.toHaveBeenCalled()

  expect(navigation.replace).not.toHaveBeenCalled()
})

// ========================================
// 测试 3：503 后服务器确认登录失效
// ========================================

test('503 后收到 401 时清理旧身份并跳转登录页', async () => {
  const navigation = createProtectedNavigation()

  const originalKey =
    navigation.routeViewKey.value

  mocks.getIdentity.mockRejectedValueOnce(
    new ApiError(503, '服务故障', 'http'),
  )

  await revalidateAuth()

  // 服务恢复，但当前 Cookie 已失效
  mocks.getIdentity.mockRejectedValueOnce(
    new ApiError(401, '登录已失效', 'http'),
  )

  await revalidateAuth()

  expect(navigation.auth.status.value).toBe(
    'guest',
  )

  expect(navigation.auth.user.value).toBeNull()

  // 旧账号的受保护组件不能继续显示
  expect(navigation.canRenderRoute.value).toBe(false)

  // 身份轮次必须改变
  expect(navigation.routeViewKey.value).not.toBe(
    originalKey,
  )

  // 清理旧账号聊天及会话
  expect(mocks.resetChat).toHaveBeenCalledTimes(1)

  // 跳转登录页面
  expect(navigation.replace).toHaveBeenCalledWith({
    name: 'login',
    query: {
      returnTo: '/submit',
    },
  })
})

// ========================================
// 测试 4：503 后切换到另一个账号
// ========================================

test('503 后发现账号变化时清理旧数据并更换页面 key', async () => {
  const navigation = createProtectedNavigation()

  const originalKey =
    navigation.routeViewKey.value

  const originalRound =
    navigation.auth.authRound.value

  mocks.getIdentity.mockRejectedValueOnce(
    new ApiError(503, '服务故障', 'http'),
  )

  await revalidateAuth()

  // 其他标签页已将共享 Cookie 切换到账号 B
  mocks.getIdentity.mockResolvedValueOnce(accountB)

  await revalidateAuth()

  expect(navigation.auth.status.value).toBe(
    'authenticated',
  )

  expect(navigation.auth.user.value?.id).toBe(
    'account-b',
  )

  expect(navigation.auth.authRound.value).toBe(
    originalRound + 1,
  )

  expect(navigation.routeViewKey.value).not.toBe(
    originalKey,
  )

  expect(mocks.resetChat).toHaveBeenCalledTimes(1)
})

// ========================================
// 测试 5：游客遇到 503 不保留私有页面
// ========================================

test('没有已登录身份时遇到 503 不能显示私有页面', async () => {
  const auth = useAuth()

  // 先模拟当前登录身份已被确认失效
  invalidateAuthFromProtected401(
    auth.authRound.value,
  )

  mocks.resetChat.mockClear()

  const navigation = createProtectedNavigation()

  expect(navigation.auth.status.value).toBe(
    'guest',
  )

  mocks.getIdentity.mockRejectedValueOnce(
    new ApiError(503, '服务故障', 'http'),
  )

  await revalidateAuth()

  expect(navigation.auth.status.value).toBe(
    'unavailable',
  )

  expect(navigation.auth.user.value).toBeNull()

  // 没有此前可信身份，就不能保留受保护组件
  expect(navigation.canRenderRoute.value).toBe(false)

  expect(navigation.replace).toHaveBeenCalledWith({
    name: 'auth-unavailable',
    query: {
      returnTo: '/submit',
    },
  })
})
