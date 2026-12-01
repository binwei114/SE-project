import type { Page, Route } from '@playwright/test'
import { chatSseBody } from './chatSse'

export async function mockChatIdentity(page: Page) {
  await page.route('**/api/auth/me', route => route.fulfill({
    status: 200,
    json: {
      code: 0,
      message: 'ok',
      data: {
        user: {
          id: 'p4-stream-test',
          email: 'stream-test@stu.pku.edu.cn',
          display_name: '流式对话测试用户',
        },
        expires_at: new Date(
          Date.now() + 86_400_000,
        ).toISOString(),
      },
    },
  }))
}

export function fulfillChat(
  route: Route,
  data: Parameters<typeof chatSseBody>[0],
) {
  return route.fulfill({
    status: 200,
    contentType: 'text/event-stream; charset=utf-8',
    body: chatSseBody(data),
  })
}
