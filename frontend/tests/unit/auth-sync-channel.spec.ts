
import {
  afterEach,
  beforeEach,
  expect,
  test,
  vi,
} from 'vitest'

// 模拟多个同源标签页的 BroadcastChannel
class FakeBroadcastChannel {
  static instances: FakeBroadcastChannel[] = []

  private listeners = new Set<
    (event: { data: unknown }) => void
  >()

  constructor(public name: string) {
    FakeBroadcastChannel.instances.push(this)
  }

  postMessage(data: unknown) {
    for (const instance of FakeBroadcastChannel.instances) {
      if (
        instance !== this &&
        instance.name === this.name
      ) {
        for (const listener of instance.listeners) {
          listener({ data })
        }
      }
    }
  }

  addEventListener(
    type: string,
    listener: (event: { data: unknown }) => void,
  ) {
    if (type === 'message') {
      this.listeners.add(listener)
    }
  }

  removeEventListener(
    type: string,
    listener: (event: { data: unknown }) => void,
  ) {
    if (type === 'message') {
      this.listeners.delete(listener)
    }
  }
}

beforeEach(() => {
  vi.resetModules()
  FakeBroadcastChannel.instances = []
  vi.stubGlobal(
    'BroadcastChannel',
    FakeBroadcastChannel,
  )
})

afterEach(() => {
  vi.unstubAllGlobals()
})

test('身份变化通知不包含用户敏感信息', async () => {
  // 模拟另一个标签页
  const receiver = new FakeBroadcastChannel(
    'se-project-auth-state',
  )

  const received: unknown[] = []

  receiver.addEventListener('message', (event) => {
    received.push(event.data)
  })

  const { publishAuthChange } =
    await import('../../src/auth/authSyncChannel')

  publishAuthChange()

  expect(received).toEqual([
    { type: 'auth-changed' },
  ])
})

test('收到身份变化通知后触发回调', async () => {
  const {
    subscribeToAuthChanges,
  } = await import('../../src/auth/authSyncChannel')

  const onChange = vi.fn()
  const unsubscribe = subscribeToAuthChanges(onChange)

  const otherTab = new FakeBroadcastChannel(
    'se-project-auth-state',
  )

  // 其他消息不触发身份更新
  otherTab.postMessage({ type: 'unrelated' })

  expect(onChange).not.toHaveBeenCalled()

  // 身份变化通知应触发回调
  otherTab.postMessage({ type: 'auth-changed' })

  expect(onChange).toHaveBeenCalledTimes(1)

  // 取消订阅后不再接收通知
  unsubscribe()

  otherTab.postMessage({ type: 'auth-changed' })

  expect(onChange).toHaveBeenCalledTimes(1)
})

test('不支持 BroadcastChannel 时安全降级', async () => {
  vi.stubGlobal('BroadcastChannel', undefined)

  const {
    publishAuthChange,
    subscribeToAuthChanges,
  } = await import('../../src/auth/authSyncChannel')

  const onChange = vi.fn()

  expect(() => {
    const unsubscribe =
      subscribeToAuthChanges(onChange)

    publishAuthChange()
    unsubscribe()
  }).not.toThrow()

  expect(onChange).not.toHaveBeenCalled()
})
