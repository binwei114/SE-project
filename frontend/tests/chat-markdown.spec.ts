import { test as historyFixtureTest } from '@playwright/test'
import { mockEmptyChatHistory } from './helpers/chatHistoryBrowser'
import { fulfillChat, mockChatIdentity } from './helpers/chatBrowser'
import { expect, test, type Page } from '@playwright/test'

async function answerWith(page: Page, reply: string) {
  await mockChatIdentity(page)
  await page.route('**/api/chat/stream', route => fulfillChat(route, {
    session_id: 'markdown-test', reply, no_relevant_info: false,
    references: [{ mentor_id: 12, mentor_name: '测试导师', field: 'topics',
      snippet: '测试课题', url: '/mentors/12', reason: '符合兴趣' }],
  }))
  await page.goto('/')
  await page.getByRole('textbox', { name: '输入问题' }).fill('**我的兴趣**')
  await page.getByRole('button', { name: '发送', exact: true }).click()
}

test('AI answers render Markdown while user text and reference cards keep their meaning', async ({ page }) => {
  await answerWith(page, '## 推荐方向\n\n**人工智能**与*系统*、~~旧方向~~。\n\n1. 阅读论文\n2. 联系导师\n\n> 先核对资料\n\n[学术主页](https://example.com/profile)\n\n[1]')
  const answer = page.locator('.assistant .bubble')
  await expect(answer.getByRole('heading', { name: '推荐方向', level: 2 })).toBeVisible()
  await expect(answer.locator('strong')).toHaveText('人工智能')
  await expect(answer.locator('em')).toHaveText('系统')
  await expect(answer.locator('s')).toHaveText('旧方向')
  await expect(answer.locator('ol li')).toHaveText(['阅读论文', '联系导师'])
  await expect(answer.locator('blockquote')).toContainText('先核对资料')
  const link = answer.getByRole('link', { name: '学术主页', exact: true })
  await expect(link).toHaveAttribute('target', '_blank')
  await expect(link).toHaveAttribute('rel', 'noopener noreferrer')
  await link.focus()
  await expect(link).toBeFocused()
  await expect(answer).toContainText('[1]')
  await expect(page.locator('.user .bubble')).toHaveText('**我的兴趣**')
  await expect(page.locator('.user strong')).toHaveCount(0)
  await expect(page.getByRole('link', { name: /测试导师/ })).toHaveAttribute('href', '/mentors/12')
})

test('model content cannot execute HTML, create unsafe links or load remote images', async ({ page }) => {
  const imageRequests: string[] = []
  page.on('request', request => { if (request.url().includes('untrusted.invalid')) imageRequests.push(request.url()) })
  await answerWith(page, '<img src="https://untrusted.invalid/raw" onerror="window.markdownAttack=1">\n\n<script>window.markdownAttack=1</script>\n\n[危险链接](javascript:alert(1))\n\n![图片说明](https://untrusted.invalid/image.png)\n\n```html\n<script>example()</script>\n```')
  const answer = page.locator('.assistant .bubble')
  await expect(answer.locator('pre code')).toContainText('<script>example()</script>')
  await expect(answer.locator('img, script, iframe, [onerror], a[href^="javascript:"]')).toHaveCount(0)
  expect(await page.evaluate(() => 'markdownAttack' in window)).toBe(false)
  expect(imageRequests).toEqual([])
})

for (const width of [1280, 390, 320]) {
  test(`wide tables and code stay within the chat at ${width}px`, async ({ page }, testInfo) => {
    await page.setViewportSize({ width, height: 900 })
    const longText = 'ResearchDirection'.repeat(12)
    await answerWith(page, `## 导师对比\n\n| 导师 | 研究方向 |\n| --- | --- |\n| 测试导师 | ${longText} |\n\n\`\`\`text\n${longText}\n\`\`\`\n\n后续建议：阅读论文，核对来源。`)
    const answer = page.locator('.assistant .bubble')
    await expect(answer.getByRole('table')).toBeVisible()
    await expect(answer.locator('pre code')).toContainText(longText)
    const regions = answer.getByRole('region')
    await expect(regions).toHaveCount(2)
    for (const region of await regions.all()) {
      await region.focus()
      await expect(region).toBeFocused()
      expect(await region.evaluate(element => element.scrollWidth > element.clientWidth)).toBe(true)
    }
    const bounds = await answer.boundingBox()
    expect(bounds!.x).toBeGreaterThanOrEqual(0)
    expect(bounds!.x + bounds!.width).toBeLessThanOrEqual(width)
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
    await answer.scrollIntoViewIfNeeded()
    await page.screenshot({ path: testInfo.outputPath(`markdown-${width}.png`) })
  })
}

historyFixtureTest.beforeEach(async ({ page }) => {
  await mockEmptyChatHistory(page)
})
