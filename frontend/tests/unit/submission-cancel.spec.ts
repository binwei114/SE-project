
import {
  afterEach,
  beforeEach,
  expect,
  test,
  vi,
} from 'vitest'

import { submitMentor } from '../../src/api/mentors'
import { acceptVerifiedLogin, useAuth } from '../../src/auth/useAuth'
import type { MentorSubmission } from '../../src/api/types'

const input: MentorSubmission = {
  name: '测试导师',
  title: '教授',
  college: '测试学院',
  major: '',
  research_directions: ['地理信息科学'],
  topics: [],
  description: '',
  tags: [],
  papers: [],
}

beforeEach(() => {
  acceptVerifiedLogin({
    user: {
      id: 'submission-test-user',
      email: 'submission@stu.pku.edu.cn',
      display_name: '提交测试用户',
    },
    expires_at: '2099-01-01T00:00:00Z',
  })
})

afterEach(() => {
  vi.unstubAllGlobals()
})

test('取消资料提交会中断请求，但不会退出登录', async () => {
  const fetchMock = vi.fn(
    (_url: string, options: RequestInit) =>
      new Promise<Response>((_resolve, reject) => {
        options.signal?.addEventListener(
          'abort',
          () => {
            reject(
              new DOMException(
                '请求已取消',
                'AbortError',
              ),
            )
          },
          { once: true },
        )
      }),
  )

  vi.stubGlobal('fetch', fetchMock)

  const controller = new AbortController()

  const pending = submitMentor(
    input,
    controller.signal,
  )

  expect(fetchMock).toHaveBeenCalledTimes(1)

  expect(fetchMock).toHaveBeenCalledWith(
    expect.stringContaining('/api/mentors'),
    expect.objectContaining({
      method: 'POST',
      credentials: 'same-origin',
      signal: expect.any(AbortSignal),
    }),
  )

  // 模拟退出页面时取消请求
  controller.abort()

  await expect(pending).rejects.toMatchObject({
    name: 'AbortError',
  })

  // 主动取消请求不应该导致用户退出登录
  expect(useAuth().status.value).toBe('authenticated')
})

test('切换账号后，旧提交回执不能交给新账号', async () => {
  let resolveOldRequest!: (response: Response) => void

  const fetchMock = vi.fn(
    () =>
      new Promise<Response>((resolve) => {
        resolveOldRequest = resolve
      }),
  )

  vi.stubGlobal('fetch', fetchMock)

  // A 账号发起提交
  const pending = submitMentor(input)

  // 提交还未返回时切换到 B
  acceptVerifiedLogin({
    user: {
      id: 'account-b',
      email: 'accountb@stu.pku.edu.cn',
      display_name: '账号B',
    },
    expires_at: '2099-01-01T00:00:00Z',
  })

  // 模拟旧请求此时才返回成功
  resolveOldRequest(
    new Response(
      JSON.stringify({
        code: 0,
        message: 'success',
        data: {
          id: 123,
          status: 'pending',
          message: '资料已提交',
        },
      }),
      {
        status: 200,
        headers: {
          'Content-Type': 'application/json',
        },
      },
    ),
  )

  // A 的旧回执不得返回给 B
  await expect(pending).rejects.toMatchObject({
    name: 'AbortError',
  })

  expect(useAuth().user.value?.id).toBe('account-b')
})
