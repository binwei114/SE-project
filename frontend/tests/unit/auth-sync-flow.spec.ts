
import {
  afterEach,
  beforeEach,
  expect,
  test,
  vi,
} from 'vitest'

import { ApiError } from '../../src/api/request'
import type { AuthIdentity } from '../../src/api/types'

import {
  acceptVerifiedLogin,
  invalidateAuthFromProtected401,
  revalidateAuth,
  useAuth,
} from '../../src/auth/useAuth'

// ========================================
// 1. 模拟真实认证接口和聊天清理函数
// ========================================

const mocks = vi.hoisted(() => ({
  getIdentity: vi.fn(),
  resetChat: vi.fn(),
}))

vi.mock('../../src/auth/index', () => ({
  getCurrentIdentity: mocks.getIdentity,
  logoutCurrentSession: vi.fn(),
}))

vi.mock('../../src/composables/useChatSession', () => ({
  useChatSession: () => ({
    startNew: mocks.resetChat,
  }),
}))

// ========================================
// 2. 两个测试账号
// ========================================

const accountA: AuthIdentity = {
  user: {
    id: 'account-a',
    email: 'a@stu.pku.edu.cn',
    display_name: '账号 A',
  },
  expires_at: '2099-01-01T00:00:00Z',
}

const accountB: AuthIdentity = {
  user: {
    id: 'account-b',
    email: 'b@stu.pku.edu.cn',
    display_name: '账号 B',
  },
  expires_at: '2099-01-01T00:00:00Z',
}

// ========================================
// 3. 模拟浏览器 BroadcastChannel
// ========================================

class FakeBroadcastChannel {
  static instances: FakeBroadcastChannel[] = []

  private listeners = new Set<
    (event: { data: unknown }) => void
  >()

  constructor(public name: string) {
    FakeBroadcastChannel.instances.push(this)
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
}

// ========================================
// 4. 模拟标签页 B 收到认证变化通知
// ========================================

async function connectTabB() {
  const {
    subscribeToAuthChanges,
  } = await import('../../src/auth/authSyncChannel')

  // 标签页 B 收到通知后重新查询 /me
  const unsubscribe = subscribeToAuthChanges(() => {
    void revalidateAuth()
  })

  // 标签页 A 使用同名频道发送消息
  const tabA = new FakeBroadcastChannel(
    'se-project-auth-state',
  )

  return {
    tabA,
    unsubscribe,
  }
}

function notifyAuthChanged(tabA: FakeBroadcastChannel) {
  tabA.postMessage({
    type: 'auth-changed',
  })
}

// ========================================
// 5. 每个测试开始前重置环境
// ========================================

beforeEach(() => {
  vi.resetAllMocks()
  vi.resetModules()

  FakeBroadcastChannel.instances = []

  vi.stubGlobal(
    'BroadcastChannel',
    FakeBroadcastChannel,
  )

  // 默认标签页 B 原本登录的是账号 A
  acceptVerifiedLogin(accountA)

  // 不计入测试准备阶段的聊天清理
  mocks.resetChat.mockClear()
})

afterEach(() => {
  vi.unstubAllGlobals()
})

// ========================================
// 测试 1：A 登录后，B 自动识别新登录
// ========================================

test('其他标签页登录后，当前游客标签页重新确认身份', async () => {
  const auth = useAuth()

  // 先让 B 处于游客状态
  invalidateAuthFromProtected401(
    auth.authRound.value,
  )

  expect(auth.status.value).toBe('guest')

  mocks.resetChat.mockClear()

  // 模拟共享 Cookie 已经由 A 登录成功
  // B 再请求 /me 时，服务器返回账号 A
  mocks.getIdentity.mockResolvedValueOnce(accountA)

  const { tabA, unsubscribe } = await connectTabB()

  // A 通知 B：身份发生了变化
  notifyAuthChanged(tabA)

  // B 必须重新请求 /me 并识别账号
  await vi.waitFor(() => {
    expect(auth.status.value).toBe('authenticated')
    expect(auth.user.value?.id).toBe('account-a')
  })

  expect(mocks.getIdentity).toHaveBeenCalledTimes(1)

  unsubscribe()
})

// ========================================
// 测试 2：A 退出后，B 自动清除旧身份
// ========================================

test('其他标签页退出后，当前标签页清除登录身份和聊天', async () => {
  const auth = useAuth()

  expect(auth.status.value).toBe('authenticated')

  // 模拟 A 已退出，服务器不再承认 Cookie
  mocks.getIdentity.mockRejectedValueOnce(
    new ApiError(401, '登录已失效', 'http'),
  )

  const { tabA, unsubscribe } = await connectTabB()

  notifyAuthChanged(tabA)

  await vi.waitFor(() => {
    expect(auth.status.value).toBe('guest')
    expect(auth.user.value).toBeNull()
  })

  // 原账号聊天数据必须被清理
  expect(mocks.resetChat).toHaveBeenCalledTimes(1)

  unsubscribe()
})

// ========================================
// 测试 3：同账号不清空聊天
// ========================================

test('其他标签页通知后仍为同一账号，不重置聊天', async () => {
  const auth = useAuth()
  const previousRound = auth.authRound.value

  // 模拟 /me 返回同一账号，但过期时间更新
  mocks.getIdentity.mockResolvedValueOnce({
    ...accountA,
    expires_at: '2099-02-01T00:00:00Z',
  })

  const { tabA, unsubscribe } = await connectTabB()

  notifyAuthChanged(tabA)

  // 确认本次异步请求已经真正处理完成
  await vi.waitFor(() => {
    expect(auth.expiresAt.value).toBe(
      '2099-02-01T00:00:00Z',
    )
  })

  expect(auth.status.value).toBe('authenticated')

  // 同账号不能触发身份轮次更新
  expect(auth.authRound.value).toBe(previousRound)

  // 同账号不能清除聊天消息
  expect(mocks.resetChat).not.toHaveBeenCalled()

  unsubscribe()
})

// ========================================
// 测试 4：切换账号时清除旧账号数据
// ========================================

test('其他标签页切换账号后，当前标签页清理旧账号状态', async () => {
  const auth = useAuth()
  const previousRound = auth.authRound.value

  // A 标签页已把共享 Cookie 切换至账号 B
  mocks.getIdentity.mockResolvedValueOnce(accountB)

  const { tabA, unsubscribe } = await connectTabB()

  notifyAuthChanged(tabA)

  await vi.waitFor(() => {
    expect(auth.user.value?.id).toBe('account-b')
  })

  // 必须增加身份轮次，让旧账号请求失效
  expect(auth.authRound.value).toBe(
    previousRound + 1,
  )

  // 必须清除账号 A 的聊天数据
  expect(mocks.resetChat).toHaveBeenCalledTimes(1)

  unsubscribe()
})
