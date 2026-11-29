import { test as historyFixtureTest } from '@playwright/test'
import { mockEmptyChatHistory } from './helpers/chatHistoryBrowser'
import { mockChatIdentity } from './helpers/chatBrowser'
import { expect, test } from '@playwright/test'

test('chat timeout keeps the original question available for manual retry', async ({ page }) => {
  await page.clock.install()
  await mockChatIdentity(page)
  let requested = false
  await page.route('**/api/chat/stream', () => {
    requested = true
    // Leave the external response pending.
  })
  await page.goto('/')
  const question = '超时后仍保留这段问题'
  await page.getByRole('textbox', { name: '输入问题' }).fill(question)
  await page.getByRole('button', { name: '发送', exact: true }).click()
  await expect(page.getByText('正在检索知识库')).toBeVisible()
  await expect.poll(() => requested).toBe(true)
  await page.clock.fastForward(120_000)
  await expect(page.getByText('请求超时，暂时无法确认结果')).toBeVisible()
  await expect(page.getByRole('textbox', { name: '输入问题' })).toHaveValue(question)
})

historyFixtureTest.beforeEach(async ({ page }) => {
  await mockEmptyChatHistory(page)
})
