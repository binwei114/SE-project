import {
  effectScope,
  reactive,
  ref,
  type EffectScope,
} from 'vue'

import type { RouteLocationRaw } from 'vue-router'
import { afterEach, expect, test, vi } from 'vitest'


import type { AuthStatus } from '../../src/auth/useAuth'
import { useAuthNavigation } from '../../src/auth/useAuthNavigation'

const scopes: EffectScope[] = []

function createFixture(
  name = 'submit',
  path = '/submit',
  requiresAuth = true,
) {
  const route = reactive({
    name,
    fullPath: path,
    meta: { requiresAuth },
    query: { returnTo: '/submit' },
  })

  const auth = {
    status: ref<AuthStatus>('authenticated'),
    authRound: ref(3),
  }

  const router = {
    replace: vi.fn(
      async (_target: RouteLocationRaw) => {},
    ),
  }

  const scope = effectScope()
  scopes.push(scope)

  const result = scope.run(() =>
    useAuthNavigation(route, router, auth),
  )

  if (!result) {
    throw new Error('身份导航测试初始化失败')
  }

  return {
    route,
    auth,
    router,
    ...result,
  }
}

afterEach(() => {
  for (const scope of scopes) {
    scope.stop()
  }
  scopes.length = 0
})

test('身份未确认时隐藏受保护页面', () => {
  const fixture = createFixture()

  fixture.auth.status.value = 'initializing'

  expect(fixture.canRenderRoute.value).toBe(false)
  expect(fixture.router.replace).not.toHaveBeenCalled()

  fixture.auth.status.value = 'authenticated'

  expect(fixture.canRenderRoute.value).toBe(true)
})

test('受保护页面登录失效后跳转登录', () => {
  const fixture = createFixture()

  fixture.auth.status.value = 'guest'

  expect(fixture.canRenderRoute.value).toBe(false)

  expect(fixture.router.replace).toHaveBeenCalledWith({
    name: 'login',
    query: { returnTo: '/submit' },
  })
})

test('认证服务故障时跳转恢复页面', () => {
  const fixture = createFixture()

  fixture.auth.status.value = 'unavailable'

  expect(fixture.canRenderRoute.value).toBe(false)

  expect(fixture.router.replace).toHaveBeenCalledWith({
    name: 'auth-unavailable',
    query: { returnTo: '/submit' },
  })
})

test('退出确认成功后不应滞留在恢复页面', () => {
  const fixture = createFixture()

  fixture.auth.status.value = 'logout_pending'

  expect(fixture.router.replace).toHaveBeenCalledWith({
    name: 'auth-unavailable',
    query: { returnTo: '/submit' },
  })

  // 模拟路由已经进入身份恢复页面
  fixture.route.name = 'auth-unavailable'
  fixture.route.meta.requiresAuth = false
  fixture.route.fullPath =
    '/auth-unavailable?returnTo=%2Fsubmit'

  // 服务器随后确认退出成功
  fixture.auth.status.value = 'guest'

  expect(
    fixture.router.replace,
  ).toHaveBeenLastCalledWith({
    name: 'login',
    query: { returnTo: '/submit' },
  })
})

test('公开导师库不因游客状态被重定向', () => {
  const fixture = createFixture(
    'mentors',
    '/mentors',
    false,
  )

  fixture.auth.status.value = 'guest'

  expect(fixture.canRenderRoute.value).toBe(true)
  expect(fixture.router.replace).not.toHaveBeenCalled()
})

test('账号切换会更换受保护页面的组件标识', () => {
  const fixture = createFixture()

  const oldKey = fixture.routeViewKey.value

  // A 账号切换为 B 账号，登录轮次增加
  fixture.auth.authRound.value += 1

  expect(fixture.routeViewKey.value).not.toBe(oldKey)
  expect(fixture.canRenderRoute.value).toBe(true)
})
