
// @vitest-environment jsdom

import {
  afterEach,
  beforeEach,
  expect,
  test,
  vi,
} from 'vitest'

import {
  startAuthSyncLifecycle,
} from '../../src/auth/authSyncLifecycle'

const mocks = vi.hoisted(() => ({
  subscribe: vi.fn(),
}))

vi.mock(
  '../../src/auth/authSyncChannel',
  () => ({
    subscribeToAuthChanges: mocks.subscribe,
  }),
)

let notify: () => void
let unsubscribe: ReturnType<typeof vi.fn>
let stop: (() => void) | undefined

beforeEach(() => {
  vi.clearAllMocks()

  unsubscribe = vi.fn()

  notify = () => {}

  mocks.subscribe.mockImplementation(
    (callback: () => void) => {
      notify = callback
      return unsubscribe
    },
  )
})

afterEach(() => {
  stop?.()
  stop = undefined

  vi.restoreAllMocks()
})

function start(
  revalidate: () => Promise<void>,
  isLogoutPending: () => boolean = () => false,
) {
  const setChecking = vi.fn()

  stop = startAuthSyncLifecycle({
    revalidate,
    isLogoutPending,
    setChecking,
  })

  return { setChecking }
}

test('跨标签页通知触发重新验证', async () => {
  const revalidate = vi.fn(async () => {})

  const { setChecking } = start(revalidate)

  notify()

  await vi.waitFor(() => {
    expect(revalidate).toHaveBeenCalledTimes(1)
    expect(setChecking).toHaveBeenLastCalledWith(false)
  })

  expect(setChecking).toHaveBeenCalledWith(true)
})

test('窗口获得焦点时触发重新验证', async () => {
  const revalidate = vi.fn(async () => {})

  start(revalidate)

  window.dispatchEvent(new Event('focus'))

  await vi.waitFor(() => {
    expect(revalidate).toHaveBeenCalledTimes(1)
  })
})

test('只在标签页变为可见时重新验证', async () => {
  const revalidate = vi.fn(async () => {})

  start(revalidate)

  const visibility = vi.spyOn(
    document,
    'visibilityState',
    'get',
  )

  visibility.mockReturnValue('hidden')

  document.dispatchEvent(
    new Event('visibilitychange'),
  )

  expect(revalidate).not.toHaveBeenCalled()

  visibility.mockReturnValue('visible')

  document.dispatchEvent(
    new Event('visibilitychange'),
  )

  await vi.waitFor(() => {
    expect(revalidate).toHaveBeenCalledTimes(1)
  })
})

test('检查期间连续通知只追加一次查询', async () => {
  let finishFirst!: () => void

  const firstRequest = new Promise<void>(
    (resolve) => {
      finishFirst = resolve
    },
  )

  const revalidate = vi
    .fn()
    .mockReturnValueOnce(firstRequest)
    .mockResolvedValue(undefined)

  const { setChecking } = start(revalidate)

  notify()

  await vi.waitFor(() => {
    expect(revalidate).toHaveBeenCalledTimes(1)
  })

  // 第一次查询还未结束
  notify()
  notify()

  window.dispatchEvent(new Event('focus'))

  // 多个通知不能造成多个并行 /me 请求
  expect(revalidate).toHaveBeenCalledTimes(1)

  finishFirst()

  await vi.waitFor(() => {
    expect(revalidate).toHaveBeenCalledTimes(2)
    expect(setChecking).toHaveBeenLastCalledWith(false)
  })
})

test('停止监听后不再响应通知和焦点事件', async () => {
  const revalidate = vi.fn(async () => {})

  start(revalidate)

  stop?.()

  expect(unsubscribe).toHaveBeenCalledTimes(1)

  notify()

  window.dispatchEvent(new Event('focus'))

  await Promise.resolve()

  expect(revalidate).not.toHaveBeenCalled()
})

test('退出未确认时不能重新恢复身份', async () => {
  const revalidate = vi.fn(async () => {})

  start(revalidate, () => true)

  notify()

  window.dispatchEvent(new Event('focus'))

  await Promise.resolve()

  expect(revalidate).not.toHaveBeenCalled()
})
