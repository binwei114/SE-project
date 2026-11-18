
import type { RouteLocationNormalized } from 'vue-router'
import { resolveReturnTo } from '../auth/returnTo'
import type { AuthStatus } from '../auth/useAuth'

// 守卫只需要路由目标的两个信息
type GuardTarget = Pick<
  RouteLocationNormalized,
  'meta' | 'fullPath'
>

// 只读取登录状态，并调用身份初始化
interface GuardAuth {
  status: { readonly value: AuthStatus }
  initializeAuth: () => Promise<void>
}

/**
 * 根据身份状态决定是否允许进入目标页面。
 *
 * 公开页：直接放行
 * 已登录：允许进入受保护页
 * 游客：去登录页
 * 认证服务故障或退出未确认：去身份异常页
 */
export async function checkAuthRoute(
  to: GuardTarget,
  auth: GuardAuth,
) {
  // 公开页面不需要等待认证
  if (!to.meta.requiresAuth) {
    if (auth.status.value === 'initializing') {
      void auth.initializeAuth()
    }

    return true
  }

  // 首次访问受保护页面，先等待 /me
  if (auth.status.value === 'initializing') {
    await auth.initializeAuth()
  }

  if (auth.status.value === 'authenticated') {
    return true
  }

  // 统一使用已有的安全回跳解析器
  const returnTo = resolveReturnTo(to.fullPath)

  if (auth.status.value === 'guest') {
    return {
      name: 'login',
      query: { returnTo },
      replace: true,
    }
  }

  // unavailable / logout_pending
  return {
    name: 'auth-unavailable',
    query: { returnTo },
    replace: true,
  }
}
