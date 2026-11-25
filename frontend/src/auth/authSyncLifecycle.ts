
import {
  subscribeToAuthChanges,
} from './authSyncChannel'

interface AuthSyncLifecycleOptions {
  // 查询服务端确认当前账号
  revalidate: () => Promise<void>

  // 当前是否处于退出未确认状态
  isLogoutPending: () => boolean

  // 通知页面显示或隐藏身份检查状态
  setChecking: (checking: boolean) => void
}

/**
 * 注册跨标签页身份同步监听。
 *
 * 触发来源：
 * 1. BroadcastChannel 身份变化通知
 * 2. 浏览器窗口重新获得焦点
 * 3. 标签页从后台切回前台
 *
 * 返回停止监听的函数，供组件卸载时调用。
 */
export function startAuthSyncLifecycle(
  options: AuthSyncLifecycleOptions,
): () => void {
  let stopped = false
  let checking = false
  let checkAgain = false

  async function checkIdentity(): Promise<void> {
    if (stopped || options.isLogoutPending()) {
      return
    }

    // 已经有一次检查正在执行，
    // 记录新通知，稍后再验证一次。
    if (checking) {
      checkAgain = true
      return
    }

    checking = true
    options.setChecking(true)

    try {
      do {
        checkAgain = false

        if (stopped || options.isLogoutPending()) {
          break
        }

        await options.revalidate()
      } while (checkAgain && !stopped)
    } finally {
      checking = false

      if (!stopped) {
        options.setChecking(false)
      }
    }
  }

  function requestCheck(): void {
    // revalidateAuth 本身负责将身份查询错误
    // 转换为对应的认证状态。
    void checkIdentity()
  }

  function onVisibilityChange(): void {
    if (document.visibilityState === 'visible') {
      requestCheck()
    }
  }

  const unsubscribe = subscribeToAuthChanges(
    requestCheck,
  )

  window.addEventListener('focus', requestCheck)

  document.addEventListener(
    'visibilitychange',
    onVisibilityChange,
  )

  return () => {
    stopped = true
    checkAgain = false

    unsubscribe()

    window.removeEventListener(
      'focus',
      requestCheck,
    )

    document.removeEventListener(
      'visibilitychange',
      onVisibilityChange,
    )
  }
}
