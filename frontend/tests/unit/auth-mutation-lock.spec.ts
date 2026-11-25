
import {
  afterEach,
  expect,
  test,
  vi,
} from 'vitest'

import {
  withAuthMutationLock,
} from '../../src/auth/authMutationLock'

afterEach(() => {
  vi.unstubAllGlobals()
})

test('没有 Web Locks 时，同一标签页操作依次执行', async () => {
  vi.stubGlobal('navigator', { locks: undefined })

  const events: string[] = []

  let releaseFirst!: () => void
  let firstStarted!: () => void

  const blocker = new Promise<void>((resolve) => {
    releaseFirst = resolve
  })

  const started = new Promise<void>((resolve) => {
    firstStarted = resolve
  })

  const first = withAuthMutationLock(async () => {
    events.push('A开始')
    firstStarted()

    await blocker

    events.push('A结束')
  })

  await started

  const second = withAuthMutationLock(async () => {
    events.push('B开始')
  })

  await Promise.resolve()

  // A 尚未完成，B 不应开始
  expect(events).toEqual(['A开始'])

  releaseFirst()

  await Promise.all([first, second])

  expect(events).toEqual([
    'A开始',
    'A结束',
    'B开始',
  ])
})

test('浏览器支持 Web Locks 时使用同名排他锁', async () => {
  const lockRequest = vi.fn(
    async (
      _name: string,
      _options: unknown,
      callback: () => Promise<number>,
    ) => callback(),
  )

  vi.stubGlobal('navigator', {
    locks: {
      request: lockRequest,
    },
  })

  const result = await withAuthMutationLock(
    async () => 123,
  )

  expect(result).toBe(123)

  expect(lockRequest).toHaveBeenCalledWith(
    'se-project-auth-cookie-mutation',
    expect.objectContaining({
      mode: 'exclusive',
    }),
    expect.any(Function),
  )
})

test('等待锁时取消，不应执行认证操作', async () => {
  vi.stubGlobal('navigator', { locks: undefined })

  let releaseFirst!: () => void
  let firstStarted!: () => void

  const blocker = new Promise<void>((resolve) => {
    releaseFirst = resolve
  })

  const started = new Promise<void>((resolve) => {
    firstStarted = resolve
  })

  const first = withAuthMutationLock(async () => {
    firstStarted()
    await blocker
  })

  await started

  const controller = new AbortController()
  const operation = vi.fn(async () => 456)

  const second = withAuthMutationLock(
    operation,
    controller.signal,
  )

  const assertion = expect(second).rejects.toMatchObject({
    name: 'AbortError',
  })

  // 排队期间取消第二个操作
  controller.abort()

  releaseFirst()

  await first
  await assertion

  // 已取消的操作不能在获得锁后执行
  expect(operation).not.toHaveBeenCalled()
})
