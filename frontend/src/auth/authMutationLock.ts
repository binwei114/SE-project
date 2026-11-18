
/**
 * P3-F2：认证 Cookie 修改操作锁
 *
 * 作用：
 * 1. 对登录、退出等会修改 Cookie 的操作进行串行协调
 * 2. 支持 Web Locks 的浏览器可跨同源标签页协调
 * 3. 不支持 Web Locks 时，在当前 JS 实例内排队
 * 4. 等待锁期间取消的操作不应执行
 *
 * 注意：调用方必须将完整的认证操作放进锁中。
 */

const AUTH_LOCK_NAME = 'se-project-auth-cookie-mutation'

// 浏览器不支持 Web Locks 时使用的本地队列。
// 仅保证当前 JS 实例内串行，不保证跨标签页串行。
let localQueue: Promise<void> = Promise.resolve()

/**
 * 创建统一的取消错误。
 */
function abortError(): DOMException {
  return new DOMException(
    '认证操作已取消',
    'AbortError',
  )
}

/**
 * 串行执行可能修改登录 Cookie 的认证操作。
 *
 * 有 Web Locks：
 *   使用同名排他锁，协调同源标签页。
 *
 * 无 Web Locks：
 *   使用本地 Promise 队列，保证当前实例内串行。
 *
 * @param operation 需要在锁内执行的异步操作
 * @param signal 可选的取消信号
 * @returns operation 的执行结果
 */
export function withAuthMutationLock<T>(
  operation: () => Promise<T>,
  signal?: AbortSignal,
): Promise<T> {
  // 请求开始前已经取消，不再执行
  if (signal?.aborted) {
    return Promise.reject(abortError())
  }

  // ========================================
  // 优先使用浏览器原生 Web Locks
  // ========================================
  if (
    typeof navigator !== 'undefined' &&
    navigator.locks?.request
  ) {
    return navigator.locks.request<Promise<T>>(
      AUTH_LOCK_NAME,
      {
        mode: 'exclusive',
        ...(signal ? { signal } : {}),
      },
      async () => {
        // 等待获得锁期间可能已经取消
        if (signal?.aborted) {
          throw abortError()
        }

        // 等待完整异步操作结束后才释放锁
        return operation()
      },
    ).then<T>((result) => result)
  }

  // ========================================
  // Web Locks 不可用时的本地队列
  // ========================================

  // 排队等待前面的认证操作结束
  const task = localQueue.then(async () => {
    // 等待期间可能已经取消
    if (signal?.aborted) {
      throw abortError()
    }

    // 执行本次认证操作
    return operation()
  })

  // 不管本次操作成功还是失败，
  // 都必须允许后续任务继续执行。
  localQueue = task.then(
    () => {},
    () => {},
  )

  return task
}
