
/**
 * P3-F2：跨标签页身份变化通知
 *
 * 这里只通知其他标签页重新检查身份，
 * 不传递用户资料、验证码或登录凭证。
 */

const CHANNEL_NAME = 'se-project-auth-state'

interface AuthChangedMessage {
  type: 'auth-changed'
}

// 每个标签页复用一个 BroadcastChannel 实例
let channel: BroadcastChannel | null = null

function getChannel(): BroadcastChannel | null {
  if (typeof BroadcastChannel === 'undefined') {
    return null
  }

  if (channel) {
    return channel
  }

  try {
    channel = new BroadcastChannel(CHANNEL_NAME)
    return channel
  } catch {
    // 某些环境可能禁止使用 BroadcastChannel。
    // 后续使用窗口重新获得焦点时的 /me 检查兜底。
    return null
  }
}

/**
 * 登录或退出得到服务器确认后调用。
 *
 * 不发送任何身份资料，只发送事件类型。
 */
export function publishAuthChange(): void {
  try {
    getChannel()?.postMessage({
      type: 'auth-changed',
    } satisfies AuthChangedMessage)
  } catch {
    // 通知失败不能改变已经完成的登录或退出结果。
  }
}

/**
 * 监听其他标签页发送的身份变化通知。
 *
 * 收到通知后，调用方应重新请求 /me，
 * 不能直接相信消息中包含的身份信息。
 */
export function subscribeToAuthChanges(
  onChange: () => void,
): () => void {
  const current = getChannel()

  if (!current) {
    return () => {}
  }

  const handler = (event: MessageEvent<unknown>) => {
    const data = event.data

    if (!data || typeof data !== 'object') {
      return
    }

    if (
      (data as { type?: unknown }).type !==
      'auth-changed'
    ) {
      return
    }

    onChange()
  }

  current.addEventListener('message', handler)

  // 供组件卸载时取消监听
  return () => {
    current.removeEventListener('message', handler)
  }
}
