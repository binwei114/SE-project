
import { ref } from 'vue'
import { expect, test, vi } from 'vitest'
import { resolveReturnTo } from '../../src/auth/returnTo'
import { checkAuthRoute } from '../../src/router/authGuard'

function createAuth(initial: AuthStatus) {
  const status = ref<AuthStatus>(initial)
  const initializeAuth = vi.fn(async () => {})

  return { status, initializeAuth }
}

function route(path: string, requiresAuth: boolean) {
  return {
    fullPath: path,
    meta: { requiresAuth },
  }
}

test('游客可以直接浏览公开导师库', async () => {
  const auth = createAuth('guest')

  const result = await checkAuthRoute(
    route('/mentors', false),
    auth,
  )

  expect(result).toBe(true)
  expect(auth.initializeAuth).not.toHaveBeenCalled()
})

test('游客访问提交页，应跳转登录并保留回跳地址', async () => {
  const auth = createAuth('guest')

  const result = await checkAuthRoute(
    route('/submit', true),
    auth,
  )

  expect(result).toEqual({
    name: 'login',
    query: { returnTo: '/submit' },
    replace: true,
  })
})

test('游客访问 AI 对话页，应跳转登录', async () => {
  const auth = createAuth('guest')

  const result = await checkAuthRoute(
    route('/', true),
    auth,
  )

  expect(result).toEqual({
    name: 'login',
    query: { returnTo: '/' },
    replace: true,
  })
})

test('已登录用户可以访问受保护页面', async () => {
  const auth = createAuth('authenticated')

  const result = await checkAuthRoute(
    route('/submit', true),
    auth,
  )

  expect(result).toBe(true)
})

test('认证服务不可用时不能直接进入提交页', async () => {
  const auth = createAuth('unavailable')

  const result = await checkAuthRoute(
    route('/submit', true),
    auth,
  )

  expect(result).toEqual({
    name: 'auth-unavailable',
    query: { returnTo: '/submit' },
    replace: true,
  })
})

test('退出尚未确认时不能进入 AI 页面', async () => {
  const auth = createAuth('logout_pending')

  const result = await checkAuthRoute(
    route('/', true),
    auth,
  )

  expect(result).toEqual({
    name: 'auth-unavailable',
    query: { returnTo: '/' },
    replace: true,
  })
})

test('初始化完成并确认登录后才允许进入受保护页', async () => {
  const auth = createAuth('initializing')

  auth.initializeAuth.mockImplementation(async () => {
    auth.status.value = 'authenticated'
  })

  const result = await checkAuthRoute(
    route('/submit', true),
    auth,
  )

  expect(auth.initializeAuth).toHaveBeenCalledTimes(1)
  expect(result).toBe(true)
})

test('初始化确认是游客后，不能进入受保护页', async () => {
  const auth = createAuth('initializing')

  auth.initializeAuth.mockImplementation(async () => {
    auth.status.value = 'guest'
  })

  const result = await checkAuthRoute(
    route('/submit', true),
    auth,
  )

  expect(auth.initializeAuth).toHaveBeenCalledTimes(1)
  expect(result).toEqual({
    name: 'login',
    query: { returnTo: '/submit' },
    replace: true,
  })
})

test('访问公开页不等待身份初始化', async () => {
  const auth = createAuth('initializing')

  const result = await checkAuthRoute(
    route('/mentors', false),
    auth,
  )

  expect(result).toBe(true)
  expect(auth.initializeAuth).toHaveBeenCalledTimes(1)
})

test('游客访问审核后台，应跳转登录并保留 /admin/review 回跳地址', async () => {
  const auth = createAuth('guest')

  const result = await checkAuthRoute(
    route('/admin/review', true),
    auth,
  )

  expect(result).toEqual({
    name: 'login',
    query: { returnTo: '/admin/review' },
    replace: true,
  })
  expect(resolveReturnTo('/admin/review')).toBe('/admin/review')
  expect(resolveReturnTo('/admin/review?foo=bar')).toBe('/admin/review')
})
