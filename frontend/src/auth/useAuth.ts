
import { computed, readonly, ref } from 'vue'
import { ApiError } from '../api/request'
import type { AuthIdentity } from '../api/types'
import { getCurrentIdentity } from './index'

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

/**
 * 初始化登录状态。
 * 正常成功：authenticated
 * 401：guest
 * 网络或服务故障：unavailable
 */
export function initializeAuth(): Promise<void> {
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
  }
}
