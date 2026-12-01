import { effectScope, reactive, ref } from 'vue'
import { expect, test, vi } from 'vitest'
import { useAuthNavigation } from '../../src/auth/useAuthNavigation'
import type { AuthStatus } from '../../src/auth/useAuth'

test('mentor library keeps its component across filter and pagination changes', () => {
  const scope = effectScope()

  const route = reactive({
    name: 'mentors',
    fullPath: '/mentors',
    meta: { requiresAuth: false },
    query: {},
  })

  const auth = {
    status: ref<AuthStatus>('guest'),
    authRound: ref(1),
  }

  const router = {
    replace: vi.fn().mockResolvedValue(undefined),
  }

  try {
    const navigation = scope.run(() =>
      useAuthNavigation(route, router, auth),
    )!

    const originalKey = navigation.routeViewKey.value

    route.fullPath = '/mentors?research_direction=AI&page=1'
    expect(navigation.routeViewKey.value).toBe(originalKey)

    route.fullPath = '/mentors?research_direction=AI&page=2'
    expect(navigation.routeViewKey.value).toBe(originalKey)

    route.fullPath = '/mentors'
    expect(navigation.routeViewKey.value).toBe(originalKey)

    route.name = 'mentor-detail'
    route.fullPath = '/mentors/12'
    expect(navigation.routeViewKey.value).not.toBe(originalKey)

    const detailKey = navigation.routeViewKey.value

    route.fullPath = '/mentors/21'
    expect(navigation.routeViewKey.value).not.toBe(detailKey)

    route.name = 'chat'
    route.fullPath = '/'
    route.meta.requiresAuth = true
    auth.status.value = 'authenticated'

    const privateKey = navigation.routeViewKey.value

    auth.authRound.value += 1
    expect(navigation.routeViewKey.value).not.toBe(privateKey)
  } finally {
    scope.stop()
  }
})
