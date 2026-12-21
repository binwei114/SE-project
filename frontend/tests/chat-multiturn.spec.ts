import { test as historyFixtureTest } from '@playwright/test'
import { mockEmptyChatHistory } from './helpers/chatHistoryBrowser'
import { mockChatIdentity } from './helpers/chatBrowser'
import { expect, test } from '@playwright/test'
import { chatSseBody } from './helpers/chatSse'

// 多轮对话冒烟（feat: implement multi-turn chat frontend，cherry-pick 自 feat/chat-multiturn-frontend-v2）：
// 覆盖该提交无测试的部分——多轮消息按序渲染、后续请求回传后端签发的 session_id、
// 出错消息可重试且重试沿用同一会话键。
test('多轮消息按序渲染、回传 session_id，出错消息可重试', async ({ page }) => {
  const requests: { message: string; sessionId?: string }[] = []
  let failNext = false

  await page.route('**/api/chat/stream', async (route) => {
    const body = route.request().postDataJSON() as { message: string; session_id?: string }
    requests.push({ message: body.message, sessionId: body.session_id })

    if (failNext) {
      failNext = false
      await route.fulfill({
        status: 500,
        contentType: 'application/json',
        body: JSON.stringify({ code: 500, message: '服务内部错误', data: null }),
      })
      return
    }

    await route.fulfill({
      status: 200,
      contentType: 'text/event-stream; charset=utf-8',
      body: chatSseBody({
        session_id: 'sess-smoke',
        reply: `回答：${body.message}`,
        references: [],
        no_relevant_info: false,
      }),
    })
  })

  await mockChatIdentity(page)
  await page.goto('/')

  // 第一轮：建立后端签发的会话，回答按序渲染。
  await page.getByRole('textbox', { name: '输入问题' }).fill('第一轮问题')
  await page.getByRole('button', { name: '发送', exact: true }).click()
  await expect(page.getByText('回答：第一轮问题')).toBeVisible()

  // 第二轮：服务端 500 → 错误态，问题保留在消息列表中。
  failNext = true
  await page.getByRole('textbox', { name: '输入问题' }).fill('第二轮问题')
  await page.getByRole('button', { name: '发送', exact: true }).click()
  await expect(page.getByText('服务内部错误')).toBeVisible()

  // 重试：同一问题重新发送（不再手工输入），且不丢会话上下文
  // （重试请求必须回传后端签发的 session_id）。
  await page.getByRole('button', { name: '重试' }).click()
  await expect(page.getByText('回答：第二轮问题')).toBeVisible()

  const log = page.getByRole('log', { name: '对话记录' })
  await expect(log.getByText('第一轮问题', { exact: true })).toBeVisible()
  await expect(log.getByText('回答：第一轮问题', { exact: true })).toBeVisible()
  await expect(log.getByText('第二轮问题', { exact: true })).toBeVisible()
  await expect(log.getByText('回答：第二轮问题', { exact: true })).toBeVisible()

  // 请求级断言：首轮不带 session_id；次轮（失败）与重试均回传后端签发的会话键。
  expect(requests.map((item) => item.message)).toEqual([
    '第一轮问题',
    '第二轮问题',
    '第二轮问题',
  ])
  expect(requests[0].sessionId).toBeUndefined()
  expect(requests[1].sessionId).toBe('sess-smoke')
  expect(requests[2].sessionId).toBe('sess-smoke')
})

historyFixtureTest.beforeEach(async ({ page }) => {
  await mockEmptyChatHistory(page)
})

test('导师探索页的新对话清空共享消息和会话标识', async ({ page }) => {
  await mockChatIdentity(page)
  const ids: Array<string | undefined> = []
  await page.route('**/api/mentors?*', route => route.fulfill({
    json: { code: 0, message: 'ok', data: { items: [], total: 0, page: 1, page_size: 20 } },
  }))
  await page.route('**/api/chat/stream', route => {
    const body = route.request().postDataJSON()
    ids.push(body.session_id)
    return route.fulfill({
      contentType: 'text/event-stream',
      body: chatSseBody({ session_id: 'old-session', reply: '回答' + body.message, references: [], no_relevant_info: false }),
    })
  })
  async function send(text: string) {
    await page.getByRole('textbox', { name: '输入问题' }).fill(text)
    await page.getByRole('button', { name: '发送', exact: true }).click()
    await expect(page.getByText('回答' + text)).toBeVisible()
  }
  await page.goto('/')
  await send('旧问题')
  await page.getByRole('link', { name: '导师探索' }).click()
  await expect(page).toHaveURL(/\/mentors$/)
  await page.getByRole('button', { name: '新对话', exact: true }).click()
  await expect(page.getByRole('textbox', { name: '输入问题' })).toBeVisible()
  await expect(page.getByText('旧问题')).toHaveCount(0)
  await send('新问题')
  expect(ids).toEqual([undefined, undefined])
})
