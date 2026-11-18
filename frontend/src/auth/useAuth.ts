import { withAuthMutationLock } from './authMutationLock'
import { computed, readonly, ref } from 'vue'
import { useChatSession } from '../composables/useChatSession'
import { ApiError } from '../api/request'
import type { AuthIdentity } from '../api/types'
import { getCurrentIdentity, logoutCurrentSession } from './index'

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

// 身份轮次：防止旧请求覆盖新的身份状态
const authRound = ref(0)

// 同时发起的初始化合并为一个请求
let pendingInitialization: Promise<void> | null = null
let pendingLogout: Promise<void> | null = null

/**
 * 初始化登录状态。
 * 正常成功：authenticated
 * 401：guest
 * 网络或服务故障：unavailable
 */
export function initializeAuth(): Promise<void> {
  if (status.value === 'logout_pending') {
    return Promise.resolve()
  }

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

      // 旧请求不能覆盖新一轮身份结果
      if (round !== authRound.value) return

      identity.value = result
      status.value = 'authenticated'
    } catch (error) {
      if (round !== authRound.value) return

      identity.value = null

      if (error instanceof ApiError && error.status === 401) {
        status.value = 'guest'
        return
      }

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

/**
 * 请求退出当前账号。
 *
 * 成功：guest
 * 网络或服务失败：logout_pending，允许重试
 *
 * 退出期间先隐藏账号信息，并取消旧聊天请求。
 */
export function logoutAuth(): Promise<void> {
  // 多次点击退出时复用同一个请求
  if (pendingLogout) {
    return pendingLogout
  }

  // 使旧身份查询的结果失效
  const round = ++authRound.value

  // 立即隐藏旧账号资料
  identity.value = null
  status.value = 'logout_pending'
  errorMessage.value = ''

  // 清除旧账号聊天记录、session_id 和未完成请求
  useChatSession().startNew()

  const task = (async () => {
    try {
      // 真正的凭证撤销由服务器完成
      await withAuthMutationLock(
        () => logoutCurrentSession(),
    )

      if (round !== authRound.value) return

      status.value = 'guest'
      errorMessage.value = ''
    } catch (error) {
      if (round === authRound.value) {
        status.value = 'logout_pending'
        errorMessage.value =
          '退出尚未得到服务器确认，请检查网络后重试退出'
      }

      // 将错误交给调用它的页面处理
      throw error
    }
  })()

  pendingLogout = task

  // 成功或失败后允许后续操作。
  // 失败时状态仍为 logout_pending，可重新调用本函数。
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

/**
 * 受保护业务接口返回 401 时调用。
 *
 * expectedRound 是请求发出时的身份轮次。
 * 只有请求仍属于当前已登录账号，才能使身份失效。
 *
 * 返回 true：本次确实清除了当前身份。
 * 返回 false：属于旧账号或身份已变化，不应处理。
 */
export function invalidateAuthFromProtected401(
  expectedRound: number,
): boolean {
  // 迟到的旧账号请求，不允许影响新账号
  if (expectedRound !== authRound.value) {
    return false
  }

  // 只有当前仍处于已登录状态时才进行失效处理
  if (status.value !== 'authenticated') {
    return false
  }

  // 让此前发出的旧请求全部失效
  authRound.value += 1

  // 清空当前身份
  identity.value = null
  status.value = 'guest'
  errorMessage.value = ''

  // 清理聊天记录、会话 ID，并取消未完成的聊天请求
  useChatSession().startNew()

  return true
}

/**
 * 供页面和路由守卫使用的共享状态入口。
 */
export function useAuth() {
  const user = computed(() => identity.value?.user ?? null)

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
    logoutAuth,
  }
}

/**
 * 仅在登录接口返回可信身份且页面完成目标邮箱核对后调用。
 *
 * 接管新身份之前，先让旧身份轮次失效，
 * 并清除之前账号的对话 ID、消息与未完成请求。
 */

/**
 * 接管已经通过邮箱核对的登录身份。
 *
 * 退出尚未得到服务器确认时，禁止新身份
 * 覆盖 logout_pending 状态。
 *
 * 返回 true：成功接管身份。
 * 返回 false：当前仍有未完成的退出操作。
 */
export function acceptVerifiedLogin(
  nextIdentity: AuthIdentity,
): boolean {
  // 退出期间不能接受新的登录身份
  if (status.value === 'logout_pending') {
    return false
  }

  // 使旧账号请求的结果失效
  authRound.value += 1

  // 清除原账号聊天消息、会话 ID 和未完成请求
  useChatSession().startNew()

  // 接管新身份
  identity.value = nextIdentity
  status.value = 'authenticated'
  errorMessage.value = ''

  return true
}
