import { watch } from 'vue'
import { requestSse } from '../api/stream/requestSse'
import type { ChatSseFrame } from '../api/stream/chatSseParser'


import {
  ApiError,
  request,
  type RequestOptions,
} from '../api/request'

import {
  invalidateAuthFromProtected401,
  useAuth,
} from './useAuth'

/**
 * 供需要登录的业务接口调用。
 *
 * 与普通 request() 的区别：
 * 1. 请求发出前必须已登录
 * 2. 记录请求所属的身份轮次
 * 3. 当前账号的 HTTP 401 会使身份失效
 * 4. 旧账号的成功响应也不能交给新账号页面
 *
 * 登录、获取验证码、查询 /me、退出等认证接口
 * 不应使用这个函数。
 */
export async function protectedRequest<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const auth = useAuth()

  // 不允许在身份尚未确认或退出未完成时
  // 发起需要登录的业务请求。
  if (auth.status.value !== 'authenticated') {
    throw new ApiError(
      0,
      '当前尚未确认登录身份，请先完成认证',
      'business',
    )
  }

  // 保存发起请求时的账号轮次
  const requestRound = auth.authRound.value

  try {
    // 始终使用同源凭证策略
    const result = await request<T>(path, {
      ...options,
      credentials: 'same-origin',
    })

    // 即使请求成功，如果在等待期间已经换了账号，
    // 也不能将旧账号的数据返回给当前页面。
    if (
      auth.authRound.value !== requestRound ||
      auth.status.value !== 'authenticated'
    ) {
      throw new DOMException(
        '账号身份已经变化，已忽略过期请求结果',
        'AbortError',
      )
    }

    return result
  } catch (error) {
    // 只处理受保护业务接口明确返回的 HTTP 401。
    // 403、410、429、503、网络错误均不触发身份失效。
    if (
      error instanceof ApiError &&
      error.kind === 'http' &&
      error.status === 401
    ) {
      invalidateAuthFromProtected401(requestRound)
    }

    // 保留原始错误，让业务页面继续处理提示。
    throw error
  }
}


/**
 * Protected SSE request.
 * Check the identity before sending and before delivering
 * each frame. Abort the stream when the account changes.
 */
export async function protectedStreamRequest(
  path: string,
  options: RequestOptions,
  onFrame: (frame: ChatSseFrame) => void,
): Promise<void> {
  const auth = useAuth()

  if (auth.status.value !== 'authenticated') {
    throw new ApiError(
      0,
      '当前尚未确认登录身份，请先完成认证',
      'business',
    )
  }

  const requestRound = auth.authRound.value

  const controller = new AbortController()
  const callerSignal = options.signal

  const cancel = () => controller.abort()

  const isCurrent = () =>
    auth.authRound.value === requestRound &&
    auth.status.value === 'authenticated'

  function ensureCurrent() {
    if (!isCurrent() || controller.signal.aborted) {
      throw new DOMException(
        '请求已取消或账号身份已经变化',
        'AbortError',
      )
    }
  }

  if (callerSignal?.aborted) cancel()

  callerSignal?.addEventListener(
    'abort',
    cancel,
    { once: true },
  )

  const stopWatching = watch(
    [auth.authRound, auth.status],
    () => {
      if (!isCurrent()) cancel()
    },
    { flush: 'sync' },
  )

  try {
    ensureCurrent()

    await requestSse(
      path,
      {
        ...options,
        credentials: 'same-origin',
        signal: controller.signal,
      },
      (frame) => {
        ensureCurrent()
        onFrame(frame)
      },
    )

    ensureCurrent()
  } catch (error) {
    if (
      isCurrent() &&
      !controller.signal.aborted &&
      error instanceof ApiError &&
      error.kind === 'http' &&
      error.status === 401
    ) {
      invalidateAuthFromProtected401(requestRound)
    }

    throw error
  } finally {
    stopWatching()

    callerSignal?.removeEventListener(
      'abort',
      cancel,
    )
  }
}
