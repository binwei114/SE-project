
import {
  computed,
  watch,
  type Ref,
} from 'vue'

import type {
  RouteLocationNormalizedLoaded,
  Router,
} from 'vue-router'

import { resolveReturnTo } from './returnTo'
import type { AuthStatus } from './useAuth'

type AuthNavigationRoute = Pick<
  RouteLocationNormalizedLoaded,
  'name' | 'fullPath' | 'meta' | 'query'
>

interface AuthNavigationState {
  status: Readonly<Ref<AuthStatus>>
  authRound: Readonly<Ref<number>>
}

/**
 * 协调当前页面与登录状态。
 *
 * 进入页面前的检查仍由 authGuard.ts 负责。
 * 这里处理用户已经停留在页面期间的身份变化。
 */
export function useAuthNavigation(
  route: AuthNavigationRoute,
  router: Pick<Router, 'replace'>,
  auth: AuthNavigationState,
) {
  // 未确认身份时，不允许显示受保护页面
  const canRenderRoute = computed(() =>
    !route.meta.requiresAuth ||
    auth.status.value === 'authenticated',
  )

  // 身份轮次变化时重新创建受保护页面组件。
  // 防止 A 账号的表单草稿或回执被 B 账号继承。
  const routeViewKey = computed(() =>
    route.meta.requiresAuth
      ? `private:${route.fullPath}:${auth.authRound.value}`
      : `public:${route.fullPath}`,
  )

  watch(
    auth.status,
    (nextStatus) => {
      const protectedPage = Boolean(
        route.meta.requiresAuth,
      )

      const recoveryPage =
        route.name === 'auth-unavailable'

      // 只有受保护页面和身份恢复页面
      // 需要处理这些身份状态变化。
      if (!protectedPage && !recoveryPage) {
        return
      }

      // 从恢复页面跳转时使用原来的安全回跳地址。
      const returnTo = resolveReturnTo(
        recoveryPage
          ? route.query.returnTo
          : route.fullPath,
      )

      if (nextStatus === 'guest') {
        void router.replace({
          name: 'login',
          query: { returnTo },
        })
        return
      }

      // 身份恢复页面本身不需要再次跳转到自己
      if (!protectedPage) {
        return
      }

      if (
        nextStatus === 'unavailable' ||
        nextStatus === 'logout_pending'
      ) {
        void router.replace({
          name: 'auth-unavailable',
          query: { returnTo },
        })
      }
    },
    { flush: 'sync' },
  )

  return {
    canRenderRoute,
    routeViewKey,
  }
}
