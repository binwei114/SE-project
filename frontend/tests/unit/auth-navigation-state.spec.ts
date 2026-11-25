
import {
  afterEach,
  expect,
  test,
  vi,
} from 'vitest'

import {
  effectScope,
  reactive,
  ref,
  type EffectScope,
} from 'vue'

import { useAuthNavigation } from '../../src/auth/useAuthNavigation'
import type { AuthStatus } from '../../src/auth/useAuth'

// 保存测试创建的 Vue 响应式作用域
const scopes: EffectScope[] = []

type PageKind = 'private' | 'public' | 'recovery'

function createScenario(
  page: PageKind = 'private',
  initialStatus: AuthStatus = 'authenticated',
) {
  const scope = effectScope()
  scopes.push(scope)

  const name =
    page === 'private'
      ? 'submit'
      : page === 'public'
        ? 'mentors'
        : 'auth-unavailable'

  const fullPath =
    page === 'private'
      ? '/submit'
      : page === 'public'
        ? '/mentors'
        : '/auth-unavailable?returnTo=%2Fsubmit'

  const route = reactive({
    name,
    fullPath,
    meta: {
      requiresAuth: page === 'private',
    },
    query: {
      returnTo: '/submit',
    },
  })

  const status = ref<AuthStatus>(initialStatus)
  const authRound = ref(7)

  const replace = vi.fn(async (_to: unknown) => {})

  const navigation = scope.run(() =>
    useAuthNavigation(
      route,
      { replace },
      { status, authRound },
    ),
  )

  if (!navigation) {
    throw new Error('路由导航测试初始化失败')
  }

  return {
    route,
    status,
    authRound,
    replace,
    ...navigation,
  }
}

afterEach(() => {
  for (const scope of scopes) {
    scope.stop()
  }

  scopes.length = 0
  vi.clearAllMocks()
})

// ========================================
// 测试 1：同一身份轮次不重建受保护页面
// ========================================

test('认证状态保持不变时页面 key 不变化', () => {
  const scenario = createScenario()

  const originalKey = scenario.routeViewKey.value

  expect(scenario.canRenderRoute.value).toBe(true)

  // 同账号重新验证成功不应增加身份轮次
  scenario.status.value = 'authenticated'

  expect(scenario.routeViewKey.value).toBe(originalKey)
  expect(scenario.replace).not.toHaveBeenCalled()
})

// ========================================
// 测试 2：切换身份轮次时必须更换页面 key
// ========================================

test('身份轮次变化后重新创建受保护页面', () => {
  const scenario = createScenario()

  const originalKey = scenario.routeViewKey.value

  scenario.authRound.value += 1

  expect(scenario.routeViewKey.value).not.toBe(
    originalKey,
  )

  expect(scenario.routeViewKey.value).toBe(
    'private:/submit:8',
  )
})

// ========================================
// 测试 3：登录失效后跳转登录页
// ========================================

test('受保护页面身份失效后跳转登录', () => {
  const scenario = createScenario()

  scenario.status.value = 'guest'

  expect(scenario.canRenderRoute.value).toBe(false)

  expect(scenario.replace).toHaveBeenCalledWith({
    name: 'login',
    query: {
      returnTo: '/submit',
    },
  })
})

// ========================================
// 测试 4：503 时进入身份恢复流程
// ========================================

test('认证服务不可用时隐藏受保护内容并跳转恢复页', () => {
  const scenario = createScenario()

  scenario.status.value = 'unavailable'

  expect(scenario.canRenderRoute.value).toBe(false)

  expect(scenario.replace).toHaveBeenCalledWith({
    name: 'auth-unavailable',
    query: {
      returnTo: '/submit',
    },
  })
})

// ========================================
// 测试 5：退出未确认时不能继续操作私有页面
// ========================================

test('退出未确认时禁止显示受保护页面', () => {
  const scenario = createScenario()

  scenario.status.value = 'logout_pending'

  expect(scenario.canRenderRoute.value).toBe(false)

  expect(scenario.replace).toHaveBeenCalledWith({
    name: 'auth-unavailable',
    query: {
      returnTo: '/submit',
    },
  })
})

// ========================================
// 测试 6：公开导师库不受认证状态限制
// ========================================

test('游客及认证服务不可用时仍可浏览公开导师库', () => {
  const scenario = createScenario('public')

  const originalKey = scenario.routeViewKey.value

  scenario.status.value = 'guest'

  expect(scenario.canRenderRoute.value).toBe(true)

  scenario.status.value = 'unavailable'

  expect(scenario.canRenderRoute.value).toBe(true)
  expect(scenario.routeViewKey.value).toBe(originalKey)

  expect(scenario.replace).not.toHaveBeenCalled()
})

// ========================================
// 测试 7：身份恢复页识别游客状态
// ========================================

test('恢复页确认游客身份后跳转登录并保留回跳', () => {
  const scenario = createScenario(
    'recovery',
    'unavailable',
  )

  scenario.status.value = 'guest'

  expect(scenario.replace).toHaveBeenCalledWith({
    name: 'login',
    query: {
      returnTo: '/submit',
    },
  })
})
