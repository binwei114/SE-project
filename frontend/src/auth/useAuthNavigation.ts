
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

  // 原有测试可省略；正式 App 会传入 useAuth().user
  user?: Readonly<Ref<{ id: string } | null>>
}

/**
 * 协调当前页面与登录状态。
 *
 * 首次进入页面的权限检查由 authGuard.ts 负责。
 * 本模块处理用户停留在页面期间的身份变化。
 */
export function useAuthNavigation(
  route: AuthNavigationRoute,
  router: Pick<Router, 'replace'>,
  auth: AuthNavigationState,
) {
  /**
   * 是否保留了此前经服务器确认的用户身份。
   *
   * 仅表示本地保留了旧身份，
   * 不表示当前 Cookie 仍然有效。
   */
  const hasRetainedIdentity = computed(
    () => auth.user?.value != null,
  )

  /**
   * 已登录用户重新验证时遭遇临时服务故障。
   *
   * 这种情况不立即销毁原页面组件，
   * 但 App.vue 必须隐藏并禁止交互。
   */
  const temporarilyUnavailable = computed(
    () =>
      auth.status.value === 'unavailable' &&
      hasRetainedIdentity.value,
  )

  /**
   * 是否允许保留当前路由组件。
   *
   * 注意：此处 true 不一定意味着可以交互。
   * 503 时只是保留组件实例，实际交互由 App 阻断。
   */
  const canRenderRoute = computed(
    () =>
      !route.meta.requiresAuth ||
      auth.status.value === 'authenticated' ||
      temporarilyUnavailable.value,
  )

  /**
   * 身份轮次变化时重建受保护页面。
   *
   * 同账号重新验证不会改变 authRound，
   * 因而可以保留聊天与未提交的草稿。
   */
  const routeViewKey = computed(
    () =>
      route.meta.requiresAuth
        ? `private:${route.fullPath}:${auth.authRound.value}`
        : route.name === 'mentors'
          ? 'public:/mentors'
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

      if (!protectedPage && !recoveryPage) {
        return
      }

      const returnTo = resolveReturnTo(
        recoveryPage
          ? route.query.returnTo
          : route.fullPath,
      )

      // 服务器明确确认登录失效
      if (nextStatus === 'guest') {
        void router.replace({
          name: 'login',
          query: { returnTo },
        })
        return
      }

      if (!protectedPage) {
        return
      }

      // 已登录用户重新验证遇到 503：
      // 留在当前路由，保留原组件。
      // App.vue 将隐藏内容并禁止交互。
      if (
        nextStatus === 'unavailable' &&
        hasRetainedIdentity.value
      ) {
        return
      }

      // 首次认证失败，或者退出仍未确认，
      // 继续使用原来的身份恢复页面。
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
