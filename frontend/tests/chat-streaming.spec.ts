import { test as historyFixtureTest } from '@playwright/test'
import { mockEmptyChatHistory } from './helpers/chatHistoryBrowser'
import { expect, test, type Page } from '@playwright/test'
import { mockChatIdentity } from './helpers/chatBrowser'
import { sseFrame } from './helpers/chatSse'

interface StreamAttempt {
  controller: ReadableStreamDefaultController<Uint8Array>
  cancelled: boolean
  payload: {
    message: string
    session_id?: string
  }
}

type StreamWindow = Window & {
  __p4Attempts: StreamAttempt[]
}

async function installStreamMock(page: Page) {
  await page.addInitScript(() => {
    const attempts: StreamAttempt[] = []

    ;(window as StreamWindow).__p4Attempts = attempts

    const nativeFetch = window.fetch.bind(window)

    window.fetch = async (input, init) => {
      const url = new URL(
        input instanceof Request
          ? input.url
          : String(input),
        location.href,
      )

      if (url.pathname !== '/api/chat/stream') {
        return nativeFetch(input, init)
      }

      let controller!: ReadableStreamDefaultController<Uint8Array>

      const body = new ReadableStream<Uint8Array>({
        start(source) {
          controller = source
        },
        cancel() {
          attempt.cancelled = true
        },
      })

      const attempt: StreamAttempt = {
        controller,
        cancelled: false,
        payload: JSON.parse(String(init?.body ?? '{}')),
      }

      attempts.push(attempt)

      return new Response(body, {
        headers: {
          'Content-Type': 'text/event-stream; charset=utf-8',
        },
      })
    }
  })
}

async function waitForAttempts(page: Page, count: number) {
  await page.waitForFunction(
    count => (window as StreamWindow).__p4Attempts.length === count,
    count,
  )
}

async function push(
  page: Page,
  index: number,
  event: string,
  data: unknown,
) {
  await page.evaluate(
    ({ index, body }) => {
      const attempt = (window as StreamWindow).__p4Attempts[index]
      attempt.controller.enqueue(new TextEncoder().encode(body))
    },
    {
      index,
      body: sseFrame(event, data),
    },
  )
}

async function send(page: Page, text: string) {
  await page.getByRole('textbox', {
    name: '输入问题',
  }).fill(text)

  await page.getByRole('button', {
    name: '发送',
    exact: true,
  }).click()
}

const finalData = {
  session_id: 'browser-stream',
  no_relevant_info: false,
  degraded: [],
  references: [{
    mentor_id: 12,
    mentor_name: '测试导师',
    field: 'topics',
    snippet: '空间分析',
    reason: '匹配研究兴趣',
    url: '/mentors/12',
  }],
}

test.beforeEach(async ({ page }) => {
  await mockChatIdentity(page)
  await installStreamMock(page)
  await page.goto('/')
})

test('renders partial Markdown before done and publishes final citations', async ({ page }) => {
  await send(page, '推荐GIS方向导师')
  await waitForAttempts(page, 1)

  await expect(page.getByText('正在生成回复')).toBeVisible()

  await push(page, 0, 'meta', {
    session_id: 'browser-stream',
  })

  await push(page, 0, 'delta', {
    text: '推荐关注',
  })

  const assistant = page.locator('.assistant').last()

  await expect(assistant).toContainText('推荐关注')
  await expect(assistant).toHaveAttribute('aria-busy', 'true')
  await expect(assistant.locator('.refs')).toHaveCount(0)

  await push(page, 0, 'delta', {
    text: '**空间分析**',
  })

  await expect(assistant.locator('strong')).toHaveText('空间分析')

  await expect(page.getByRole('button', {
    name: '取消请求',
  })).toBeVisible()

  await push(page, 0, 'done', finalData)

  await expect(assistant).toHaveAttribute('aria-busy', 'false')

  await expect(page.getByRole('link', {
    name: /测试导师/,
  })).toHaveAttribute('href', '/mentors/12')

  await expect(page.getByRole('button', {
    name: '发送',
    exact: true,
  })).toBeVisible()

  await expect.poll(() => page.evaluate(
    () => (window as StreamWindow).__p4Attempts[0].cancelled,
  )).toBe(true)
})

test('stops generation and preserves only the partial draft', async ({ page }) => {
  await send(page, '测试停止生成')
  await waitForAttempts(page, 1)

  await push(page, 0, 'meta', {
    session_id: 'browser-stream',
  })

  await push(page, 0, 'delta', {
    text: '未完成的回答',
  })

  const assistant = page.locator('.assistant').last()

  await expect(assistant).toContainText('未完成的回答')

  await page.getByRole('button', {
    name: '取消请求',
  }).click()

  await expect(assistant).toHaveAttribute('aria-busy', 'false')
  await expect(assistant).toContainText('已取消本次请求')
  await expect(assistant).toContainText('未完成的回答')
  await expect(assistant.locator('.refs')).toHaveCount(0)

  await expect.poll(() => page.evaluate(
    () => (window as StreamWindow).__p4Attempts[0].cancelled,
  )).toBe(true)

  await send(page, '停止后继续提问')
  await waitForAttempts(page, 2)

  await push(page, 1, 'meta', {
    session_id: 'browser-stream',
  })

  await push(page, 1, 'delta', {
    text: '第二次回答',
  })

  await push(page, 1, 'done', finalData)

  await expect(page.locator('.assistant').last())
    .toContainText('第二次回答')
  await expect(page.locator('.assistant').last())
    .toHaveAttribute('aria-busy', 'false')
})

test('retries a stream error as a new attempt in the same session', async ({ page }) => {
  await send(page, '测试失败重试')
  await waitForAttempts(page, 1)

  await push(page, 0, 'meta', {
    session_id: 'browser-stream',
  })

  await push(page, 0, 'delta', {
    text: '失败前的草稿',
  })

  await expect(page.locator('.assistant').last())
    .toContainText('失败前的草稿')

  await push(page, 0, 'error', {
    code: 'generation_failed',
    message: '生成中断，请重试',
    session_id: 'browser-stream',
    retryable: true,
  })

  await expect(page.getByText('生成中断，请重试')).toBeVisible()

  await page.getByRole('button', {
    name: '重试',
    exact: true,
  }).click()

  await waitForAttempts(page, 2)

  const requests = await page.evaluate(
    () => (window as StreamWindow).__p4Attempts.map(
      item => item.payload,
    ),
  )

  expect(requests).toEqual([
    {
      message: '测试失败重试',
    },
    {
      message: '测试失败重试',
      session_id: 'browser-stream',
    },
  ])

  await push(page, 1, 'meta', {
    session_id: 'browser-stream',
  })

  await push(page, 1, 'delta', {
    text: '重试成功的回答',
  })

  await push(page, 1, 'done', finalData)

  await expect(page.locator('.assistant').last())
    .toContainText('重试成功的回答')

  await expect(page.locator('.assistant').last())
    .toHaveAttribute('aria-busy', 'false')

  await expect(page.locator('.user')).toHaveCount(1)
  await expect(page.locator('.assistant')).toHaveCount(1)
  await expect(page.getByText('失败前的草稿')).toHaveCount(0)
})

test('starting a new conversation cancels the old stream and resets its session', async ({ page }) => {
  await send(page, '旧会话的问题')
  await waitForAttempts(page, 1)

  await push(page, 0, 'meta', {
    session_id: 'old-session',
  })

  await push(page, 0, 'delta', {
    text: '旧会话的草稿',
  })

  await expect(page.locator('.assistant').last())
    .toContainText('旧会话的草稿')

  await page.getByRole('button', {
    name: '新对话',
    exact: true,
  }).click()

  await expect(page.getByRole('log', { name: '对话记录' }).locator('.assistant')).toHaveCount(0)
  await expect(page.getByRole('log', { name: '对话记录' }).locator('.user')).toHaveCount(0)
  await expect(page.getByRole('group', { name: '请选择', exact: true })).toBeVisible()
  await expect(page.getByRole('group', { name: '请选择', exact: true }).getByRole('radio', { checked: true })).toHaveCount(0)

  await expect.poll(() => page.evaluate(
    () => (window as StreamWindow).__p4Attempts[0].cancelled,
  )).toBe(true)

  await send(page, '新会话的问题')
  await waitForAttempts(page, 2)

  expect(await page.evaluate(
    () => (window as StreamWindow).__p4Attempts[1].payload,
  )).toEqual({
    message: '新会话的问题',
  })

  await push(page, 1, 'meta', {
    session_id: 'new-session',
  })

  await push(page, 1, 'delta', {
    text: '新会话的回答',
  })

  await push(page, 1, 'done', {
    ...finalData,
    session_id: 'new-session',
  })

  await expect(page.locator('.assistant').last())
    .toContainText('新会话的回答')

  await expect(page.locator('.assistant').last())
    .toHaveAttribute('aria-busy', 'false')

  await expect(page.getByText('旧会话的草稿')).toHaveCount(0)
  await expect(page.getByText('旧会话的问题')).toHaveCount(0)
})


test('account change cancels generation and removes the previous account conversation', async ({ page }) => {
  await send(page, '账号A的问题')
  await waitForAttempts(page, 1)

  await push(page, 0, 'meta', {
    session_id: 'account-a-session',
  })

  await push(page, 0, 'delta', {
    text: '账号A的私有回答',
  })

  await expect(page.locator('.assistant').last())
    .toContainText('账号A的私有回答')

  await page.route('**/api/auth/me', route => route.fulfill({
    status: 200,
    json: {
      code: 0,
      message: 'ok',
      data: {
        user: {
          id: 'p4-stream-account-b',
          email: 'stream-b@stu.pku.edu.cn',
          display_name: '流式测试账号B',
        },
        expires_at: new Date(
          Date.now() + 86_400_000,
        ).toISOString(),
      },
    },
  }))

  await page.evaluate(() => {
    window.dispatchEvent(new Event('focus'))
  })

  await expect(
    page.locator('.sidebar .account-name'),
  ).toHaveText('流式测试账号B')

  await expect.poll(() => page.evaluate(
    () => (window as StreamWindow).__p4Attempts[0].cancelled,
  )).toBe(true)

  await expect(page.getByRole('log', { name: '对话记录' }).locator('.assistant')).toHaveCount(0)
  await expect(page.getByRole('log', { name: '对话记录' }).locator('.user')).toHaveCount(0)
  await expect(page.getByRole('group', { name: '请选择', exact: true })).toBeVisible()
  await expect(page.getByRole('group', { name: '请选择', exact: true }).getByRole('radio', { checked: true })).toHaveCount(0)
  await expect(page.getByText('账号A的私有回答')).toHaveCount(0)

  await send(page, '账号B的问题')
  await waitForAttempts(page, 2)

  expect(await page.evaluate(
    () => (window as StreamWindow).__p4Attempts[1].payload,
  )).toEqual({
    message: '账号B的问题',
  })

  await push(page, 1, 'meta', {
    session_id: 'account-b-session',
  })

  await push(page, 1, 'delta', {
    text: '账号B的新回答',
  })

  await push(page, 1, 'done', {
    ...finalData,
    session_id: 'account-b-session',
  })

  await expect(page.locator('.assistant').last())
    .toContainText('账号B的新回答')

  await expect(page.locator('.assistant').last())
    .toHaveAttribute('aria-busy', 'false')

  await expect(page.getByText('账号A的私有回答')).toHaveCount(0)
})

historyFixtureTest.beforeEach(async ({ page }) => {
  await mockEmptyChatHistory(page)
})
