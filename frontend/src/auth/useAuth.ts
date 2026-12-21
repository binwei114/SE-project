
import { computed, readonly, ref } from 'vue'

import { useChatSession } from '../composables/useChatSession'
import { ApiError } from '../api/request'
import type { AuthIdentity, AuthUser } from '../api/types'
import { clearAdminReviewToken } from './useAdminReviewToken'

import {
  getCurrentIdentity,
  logoutCurrentSession,
} from './index'

import { withAuthMutationLock } from './authMutationLock'
import { publishAuthChange } from './authSyncChannel'

// ========================================
// 1. 认证状态类型
// ========================================

export type AuthStatus =
  | 'initializing'
  | 'authenticated'
  | 'guest'
  | 'unavailable'
  | 'logout_pending'

// 所有页面共享同一份登录状态
const status = ref<AuthStatus>('initializing')
const identity = ref<AuthIdentity | null>(null)
const errorMessage = ref('')

// 身份轮次：防止旧账号的请求覆盖新账号
const authRound = ref(0)

// 合并同时发起的初始化和退出请求
let pendingInitialization: Promise<void> | null = null
let pendingLogout: Promise<void> | null = null

// 重新验证的最新请求编号
let latestRevalidation = 0

/**
 * 每次读取最新状态。
 *
 * 避免 TypeScript 在 await 前后的控制流分析中，
 * 错误地认为状态不可能变化。
 */
function isLogoutPending(): boolean {
  return status.value === 'logout_pending'
}

// ========================================
// 2. 首次初始化登录状态
// ========================================

/**
 * 首次确认当前浏览器的登录状态。
 *
 * 200：authenticated
 * 401：guest
 * 网络故障或 503：unavailable
 *
 * 多个同时发出的初始化调用复用同一 Promise。
 */
export function initializeAuth(): Promise<void> {
  // 退出尚未确认时，不能重新恢复旧身份
  if (isLogoutPending()) {
    return Promise.resolve()
  }

  // 避免重复请求 /me
  if (pendingInitialization) {
    return pendingInitialization
  }

  const round = ++authRound.value

  status.value = 'initializing'
  identity.value = null
  errorMessage.value = ''

  const task = (async () => {
    try {
      const result = await getCurrentIdentity()

      // 旧轮次的 /me 结果不能覆盖新的身份
      if (round !== authRound.value) {
        return
      }

      identity.value = result
      status.value = 'authenticated'
      errorMessage.value = ''
    } catch (error) {
      if (round !== authRound.value) {
        return
      }

      identity.value = null

      if (
        error instanceof ApiError &&
        error.status === 401
      ) {
        status.value = 'guest'
        errorMessage.value = ''
        return
      }

      // 服务故障不能冒充未登录
      status.value = 'unavailable'

      errorMessage.value =
        '暂时无法确认登录状态，请检查网络后重试'
    }
  })()

  pendingInitialization = task

  void task.then(() => {
    if (pendingInitialization === task) {
      pendingInitialization = null
    }
  })

  return task
}

// ========================================
// 3. 退出当前账号
// ========================================

/**
 * 请求服务器撤销当前登录凭证。
 *
 * 退出开始：
 * - 立即隐藏身份
 * - 进入 logout_pending
 * - 清空聊天及取消旧请求
 *
 * 服务器确认成功：guest
 * 退出失败：保持 logout_pending，允许重试
 */
export function logoutAuth(): Promise<void> {
  // 连续点击退出时复用同一个请求
  if (pendingLogout) {
    return pendingLogout
  }

  // 让旧身份查询及旧业务请求全部失效
  const round = ++authRound.value

  identity.value = null
  status.value = 'logout_pending'
  errorMessage.value = ''

  // 清空原账号聊天消息与 session_id，并清理管理员内存凭证
  // 并取消未完成的聊天请求
  useChatSession().startNew()
  clearAdminReviewToken()

  const task = (async () => {
    try {
      // 登录、退出共用同一把认证操作锁
      await withAuthMutationLock(
        () => logoutCurrentSession(),
      )

      // 不能让旧退出结果覆盖新一轮身份
      if (round !== authRound.value) {
        return
      }

      // 只有服务器确认后，才进入游客状态
      status.value = 'guest'
      errorMessage.value = ''

      // 通知其他标签页重新确认身份
      publishAuthChange()
    } catch (error) {
      if (round === authRound.value) {
        status.value = 'logout_pending'

        errorMessage.value =
          '退出尚未得到服务器确认，请检查网络后重试退出'
      }

      // 将失败交给调用页面处理
      throw error
    }
  })()

  pendingLogout = task

  void task.then(
    () => {
      if (pendingLogout === task) {
        pendingLogout = null
      }
    },
    () => {
      if (pendingLogout === task) {
        pendingLogout = null
      }
    },
  )

  return task
}

// ========================================
// 4. 受保护请求返回 HTTP 401
// ========================================

/**
 * 当前账号的受保护业务请求返回 401 时调用。
 *
 * expectedRound 是请求发出时的身份轮次。
 *
 * 返回 true：当前账号确实被置为游客
 * 返回 false：请求属于旧身份，或者状态已变化
 */
export function invalidateAuthFromProtected401(
  expectedRound: number,
): boolean {
  // 旧账号的迟到 401 不能清除新账号
  if (expectedRound !== authRound.value) {
    return false
  }

  if (status.value !== 'authenticated') {
    return false
  }

  // 失效后阻止所有旧请求继续影响当前页面
  authRound.value += 1

  identity.value = null
  status.value = 'guest'
  errorMessage.value = ''

  // 清空旧账号聊天记录和会话 ID，并清理管理员内存凭证
  useChatSession().startNew()
  clearAdminReviewToken()

  return true
}

// ========================================
// 5. 登录成功后接管身份
// ========================================

/**
 * 仅在登录接口返回可信身份，
 * 且登录页面完成邮箱核对后调用。
 *
 * 退出尚未确认时拒绝接管新身份。
 */
export function acceptVerifiedLogin(
  nextIdentity: AuthIdentity,
): boolean {
  if (isLogoutPending()) {
    return false
  }

  // 旧账号的请求不允许覆盖新身份
  authRound.value += 1

  // 清理旧账号的聊天数据、未完成请求和管理员内存凭证
  useChatSession().startNew()
  clearAdminReviewToken()

  identity.value = nextIdentity
  status.value = 'authenticated'
  errorMessage.value = ''

  return true
}

// ========================================
// 6. 应用显示名修改结果
// ========================================

/**
 * 将 PATCH /api/me 的返回写回共享认证状态。
 *
 * 只合并同一账号的 display_name，不改变邮箱、到期时间与聊天状态。
 * 旧轮次的响应不能覆盖新账号；跨标签页只通知重新 /me，不传递资料。
 */
export function applyDisplayNameUpdate(
  updatedUser: AuthUser,
  expectedRound: number,
): boolean {
  if (
    expectedRound !== authRound.value ||
    status.value !== 'authenticated' ||
    isLogoutPending()
  ) {
    return false
  }

  const current = identity.value
  if (
    current === null ||
    current.user.id !== updatedUser.id ||
    current.user.email !== updatedUser.email
  ) {
    return false
  }

  identity.value = {
    ...current,
    user: {
      ...current.user,
      display_name: updatedUser.display_name,
    },
  }

  publishAuthChange()
  return true
}

// ========================================
// 7. 重新向服务器验证身份
// ========================================

/**
 * 重新查询 /api/auth/me。
 *
 * 与 initializeAuth() 不同：
 *
 * 1. 不在请求开始时清空现有身份
 * 2. 同一账号不增加 authRound
 * 3. 账号发生变化才清理旧账号数据
 * 4. HTTP 401 表示登录失效
 * 5. 503 或网络错误不能伪装成游客
 * 6. 旧请求不能覆盖新的认证状态
 *
 * 供跨标签页通知和窗口恢复焦点时使用。
 */
export async function revalidateAuth(): Promise<void> {
  // 退出尚未确认时，不能擅自恢复旧身份
  if (isLogoutPending()) {
    return
  }

  // 若首次初始化还未结束，先等待它完成
  if (status.value === 'initializing') {
    await initializeAuth()

    // await 之后必须重新读取实时状态
    if (isLogoutPending()) {
      return
    }
  }

  const round = authRound.value
  const checkId = ++latestRevalidation

  try {
    // 等待认证操作锁，避免 /me 查询和
    // 登录、退出造成的 Cookie 修改交错
    const result = await withAuthMutationLock(
      () => getCurrentIdentity(),
    )

    // 当前身份已变化，或已有更晚的重新验证
    // 不能用旧查询结果修改身份
    if (
      round !== authRound.value ||
      checkId !== latestRevalidation ||
      isLogoutPending()
    ) {
      return
    }

    const current = identity.value

    // 同一账号允许更新显示名称和过期时间，
    // 但不能因此清空原有聊天记录。
    const sameAccount =
      current !== null &&
      current.user.id === result.user.id &&
      current.user.email === result.user.email

    if (!sameAccount && current !== null) {
      // 服务器确认账号已从 A 变为 B
      authRound.value += 1

      // 清理 A 的聊天、会话 ID、旧请求和管理员内存凭证
      useChatSession().startNew()
      clearAdminReviewToken()
    }

    identity.value = result
    status.value = 'authenticated'
    errorMessage.value = ''
  } catch (error) {
    // 旧请求、旧账号或退出进行中的结果不处理
    if (
      round !== authRound.value ||
      checkId !== latestRevalidation ||
      isLogoutPending()
    ) {
      return
    }

    if (
      error instanceof ApiError &&
      error.status === 401
    ) {
      // 服务器明确确认没有有效登录凭证
      if (identity.value !== null) {
        authRound.value += 1

        // 清空失效账号的聊天数据和管理员内存凭证
        useChatSession().startNew()
        clearAdminReviewToken()
      }

      identity.value = null
      status.value = 'guest'
      errorMessage.value = ''
      return
    }

    // 503、网络故障、超时等不等于游客
    status.value = 'unavailable'

    errorMessage.value =
      '暂时无法重新确认登录身份，请检查网络后重试'
  }
}

// ========================================
// 8. 提供给页面和路由的共享状态
// ========================================

/**
 * 所有页面和路由守卫使用统一认证状态。
 *
 * 对外暴露只读 Ref，避免组件直接修改身份。
 */
export function useAuth() {
  const user = computed(
    () => identity.value?.user ?? null,
  )

  const expiresAt = computed(
    () => identity.value?.expires_at ?? null,
  )

  const isAuthenticated = computed(
    () => status.value === 'authenticated',
  )

  return {
    status: readonly(status),
    user,
    expiresAt,
    isAuthenticated,
    errorMessage: readonly(errorMessage),
    authRound: readonly(authRound),

    initializeAuth,
    revalidateAuth,
    logoutAuth,
    applyDisplayNameUpdate,
  }
}
