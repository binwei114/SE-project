import { mockEmptyChatHistory } from './helpers/chatHistoryBrowser'
import { fulfillChat, mockChatIdentity } from './helpers/chatBrowser'
import { expect, test, type Page, type Route } from '@playwright/test'

// Explicit contract fixtures ONLY in test interception; production never imports these.
const mentor = (id = 12) => ({ id, name: `测试导师${id}`, title: '教授', college: '测试学院', major: '', research_directions: ['人工智能', '理论'], topics: ['测试课题'], description: '接口契约测试用虚构条目', homepage_url: 'https://example.com/profile', papers: [{ title: '测试论文', url: 'https://example.com/paper' }], tags: ['NLP', '测试'], status: 'approved', created_by: 'seed', created_at: '2026-10-01T00:00:00Z', updated_at: '2026-10-01T00:00:00Z', source_url: 'https://example.com/source' })
const reply = (route: Route, data: unknown, status = 200, message = 'ok') => route.fulfill({ status, contentType: 'application/json', body: JSON.stringify({ code: status < 300 ? 0 : status, message, data }) })
test.beforeEach(async ({ page }) => {
  await page.route('**/api/mentors/colleges', route => reply(route, { items: [{ name: '测试学院', count: 1 }, { name: '新学院' }] }))
})
async function fillRequired(page: Page) {
  await page.getByLabel('姓名', { exact: false }).fill('虚构测试导师')
  await page.getByLabel('职称', { exact: false }).fill('教授')
  await page.locator('select#college').selectOption({ label: '其他（手动填写）' })
  await page.locator('#manual-college').fill('测试学院')
  await page.locator('#research_directions').selectOption(['人工智能', '理论'])
}
const evidence = 'test-results/issue30-ui'

test('server pagination, repeated filters, reset page, detail and refresh return', async ({ page }) => {
  const requests: URL[] = []
  await page.route('**/api/mentors?*', route => {
    const url = new URL(route.request().url()); requests.push(url)
    const current = Number(url.searchParams.get('page'))
    return reply(route, { items: [mentor(current === 1 ? 12 : 21)], total: 25, page: current, page_size: 20 })
  })
  await page.route('**/api/mentors/12', route => reply(route, mentor()))
  await page.goto('/mentors')
  await expect(page.getByText('测试导师12')).toBeVisible()
  await page.screenshot({ path: `${evidence}/mentors.png`, fullPage: true })
  await page.getByRole('button', { name: '下一页' }).click()
  await expect(page.getByText('测试导师21')).toBeVisible()
  await page.locator('summary').filter({ hasText: '研究方向' }).click()
  await page.getByLabel('人工智能', { exact: true }).check()
  await expect(page.getByText('测试导师12')).toBeVisible()
  await page.getByLabel('理论', { exact: true }).check()
  await page.locator('summary').filter({ hasText: '标签' }).click()
  await page.getByLabel('NLP', { exact: true }).check()
  await page.getByLabel('测试', { exact: true }).check()
  await page.locator('.college-filter > summary').click()
  await page.getByLabel('学院', { exact: true }).selectOption('测试学院')
  await expect.poll(() => requests.at(-1)?.searchParams.get('college')).toBe('测试学院')
  expect(requests.at(-1)?.searchParams.getAll('research_direction')).toEqual(['人工智能', '理论'])
  expect(requests.at(-1)?.searchParams.getAll('tag')).toEqual(['NLP', '测试'])
  expect(requests.at(-1)?.searchParams.get('page')).toBe('1')
  const listUrl = page.url()
  await page.getByRole('link', { name: /测试导师12/ }).click()
  await expect(page.getByRole('heading', { name: '测试导师12', exact: true })).toBeVisible()
  await page.screenshot({ path: `${evidence}/detail.png`, fullPage: true })
  await page.reload()
  await page.getByRole('link', { name: '← 返回导师库' }).click()
  await expect(page).toHaveURL(listUrl)
  await page.locator('.college-filter > summary').click()
  await page.getByRole('button', { name: '重置筛选' }).click()
  await expect(page).toHaveURL(/\/mentors$/)
})

test('list loading, network error retry and empty state', async ({ page }) => {
  let attempt = 0
  await page.route('**/api/mentors?*', async route => {
    if (++attempt === 1) { await new Promise(r => setTimeout(r, 300)); return route.abort() }
    return reply(route, { items: [], total: 0, page: 1, page_size: 20 })
  })
  await page.goto('/mentors')
  await expect(page.getByRole('status')).toContainText('正在加载')
  await expect(page.getByRole('alert')).toContainText('网络连接失败')
  await page.getByRole('button', { name: '重试' }).click()
  await expect(page.getByText('没有符合条件的导师。')).toBeVisible()
})

test('older list response cannot replace newer filter result', async ({ page }) => {
  await page.route('**/api/mentors?*', async route => {
    const old = !new URL(route.request().url()).searchParams.has('college')
    if (old) await new Promise(r => setTimeout(r, 600))
    await reply(route, { items: [mentor(old ? 1 : 2)], total: 1, page: 1, page_size: 20 })
  })
  await page.goto('/mentors')
  await page.locator('.college-filter > summary').click()
  await page.getByLabel('学院', { exact: true }).selectOption('新学院')
  await expect(page.getByText('测试导师2')).toBeVisible()
  await page.waitForTimeout(700)
  await expect(page.getByText('测试导师1', { exact: true })).toHaveCount(0)
})

test('detail 404, invalid id, retry, unsafe links', async ({ page }) => {
  await page.route('**/api/mentors/404', route => reply(route, {}, 404, '导师条目不存在'))
  await page.goto('/mentors/404')
  await expect(page.getByRole('heading', { name: '条目不存在或未公开' })).toBeVisible()
  await page.goto('/mentors/invalid')
  await expect(page.getByRole('heading', { name: '条目不存在或未公开' })).toBeVisible()
  let attempt = 0
  await page.route('**/api/mentors/12', route => ++attempt === 1 ? route.abort() : reply(route, { ...mentor(), homepage_url: 'javascript:alert(1)' }))
  await page.goto('/mentors/12')
  await page.getByRole('button', { name: '重试' }).click()
  await expect(page.getByText('测试论文', { exact: true })).toBeVisible()
  await expect(page.locator('a[href^="javascript:"]')).toHaveCount(0)
})

test('required, length, URL and paper validation prevents requests', async ({ page }) => {
  let posts = 0
  await mockChatIdentity(page)
  await page.route('**/api/mentors', route => { posts++; return reply(route, {}, 400, '不应发出请求') })
  await page.goto('/submit')
  await page.screenshot({ path: `${evidence}/submit.png`, fullPage: true })
  await page.getByRole('button', { name: '提交并等待审核' }).click()
  await expect(page.locator('#name')).toBeFocused()
  await expect(page.getByText('请至少选择一个研究方向')).toBeVisible()
  await fillRequired(page)
  await page.locator('#name').fill('长'.repeat(101))
  await page.locator('#description').fill('长'.repeat(2001))
  await page.locator('#topics').fill('长'.repeat(201))
  await page.locator('#tags').fill('长'.repeat(51))
  await page.locator('#homepage_url').fill('javascript:alert(1)')
  await page.getByRole('button', { name: '添加论文' }).click()
  await page.getByRole('button', { name: '提交并等待审核' }).click()
  for (const id of ['name', 'description', 'topics', 'tags', 'homepage_url', 'paper-title-0', 'paper-url-0']) await expect(page.locator(`#${id}`)).toHaveAttribute('aria-invalid', 'true')
  expect(posts).toBe(0)
})

for (const status of [200, 201]) test(`submission ${status}: payload, duplicate guard and pending receipt`, async ({ page }) => {
  let posts = 0
  let payload: any
  await page.route('**/api/mentors', async route => {
    posts++; payload = route.request().postDataJSON()
    await new Promise(r => setTimeout(r, 300))
    return reply(route, { id: 81, status: 'pending', message: '已提交，等待审核' }, status)
  })
  await mockChatIdentity(page)
  await page.goto('/submit'); await fillRequired(page)
  if (status === 200) await page.locator('#college').selectOption('新学院')
  await page.locator('#topics').fill('课题甲\n课题乙')
  await page.locator('#source_url').fill('https://example.com/source')
  await page.getByRole('button', { name: '添加论文' }).click()
  await page.locator('#paper-title-0').fill('虚构论文')
  await page.locator('#paper-url-0').fill('https://example.com/paper')
  await page.getByRole('button', { name: '提交并等待审核' }).click()
  await expect(page.getByRole('button', { name: '正在提交…' })).toBeDisabled()
  await expect(page.getByRole('status')).toContainText('条目编号：81')
  expect(posts).toBe(1)
  expect(payload.college).toBe(status === 200 ? '新学院' : '测试学院')
  expect(payload.topics).toEqual(['课题甲', '课题乙'])
  expect(payload.papers).toEqual([{ title: '虚构论文', url: 'https://example.com/paper' }])
  expect(payload).not.toHaveProperty('status'); expect(payload).not.toHaveProperty('id')
  expect(payload).not.toHaveProperty('homepage_url')
  await expect(page).toHaveURL(/\/submit$/)
  await expect(page.locator('a[href="/mentors/81"]')).toHaveCount(0)
  if (status === 201) await page.screenshot({ path: `${evidence}/pending.png`, fullPage: true })
  await page.getByRole('button', { name: '提交另一条资料' }).click()
  await expect(page.locator('#name')).toHaveValue('')
})

for (const [status, message] of [[400, 'name 不能为空'], [422, '字段类型不正确'], [429, '提交过于频繁，请稍后再试'], [503, '数据库不可用，请稍后重试']] as const) {
  test(`submission ${status} preserves message and form`, async ({ page }) => {
    await mockChatIdentity(page)
    await page.route('**/api/mentors', route => reply(route, {}, status, message))
    await page.goto('/submit'); await fillRequired(page)
    await page.getByRole('button', { name: '提交并等待审核' }).click()
    await expect(page.getByRole('alert')).toContainText(message)
    await expect(page.locator('#name')).toHaveValue('虚构测试导师')
    await expect(page.getByRole('button', { name: '提交并等待审核' })).toBeEnabled()
    if (status === 429) await page.screenshot({ path: `${evidence}/rate-limit.png`, fullPage: true })
  })
}

test('submission network failure and malformed response do not show success', async ({ page }) => {
  let calls = 0
  await mockChatIdentity(page)
  await page.route('**/api/mentors', route => ++calls === 1 ? route.abort() : route.fulfill({ status: 200, contentType: 'text/html', body: '<html>proxy error</html>' }))
  await page.goto('/submit'); await fillRequired(page)
  await page.getByRole('button', { name: '提交并等待审核' }).click()
  await expect(page.getByRole('alert')).toContainText('网络连接失败')
  await page.getByRole('button', { name: '提交并等待审核' }).click()
  await expect(page.getByRole('alert')).toContainText('无法识别')
  await expect(page.getByRole('heading', { name: '已提交，等待审核' })).toHaveCount(0)
})

test('chat reference opens live detail', async ({ page }) => {
  await mockChatIdentity(page)
  await mockEmptyChatHistory(page)
  await page.route('**/api/chat/stream', route => fulfillChat(route, { session_id: 'test-session', reply: '测试回答', references: [{ mentor_id: 12, mentor_name: '测试导师12', field: 'topics', snippet: '测试课题', url: '/mentors/12', reason: '测试' }], no_relevant_info: false }))
  await page.route('**/api/me/favorites/12', route => reply(route, { mentor_id: 12, is_favorite: false }))
  await page.route('**/api/mentors/12', route => reply(route, mentor()))
  await page.goto('/')
  await page.locator('textarea').fill('测试问题')
  await page.locator('textarea').press('Enter')
  await page.getByRole('link', { name: /测试导师12/ }).click()
  await expect(page.getByRole('heading', { name: '测试导师12', exact: true })).toBeVisible()
})

test('mobile submit has no horizontal overflow', async ({ page }) => {
  await mockChatIdentity(page)
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/submit')
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  await page.screenshot({ path: `${evidence}/submit-mobile.png`, fullPage: true })
})

test('college options failure preserves manual entry', async ({ page }) => {
  await mockChatIdentity(page)
  await page.route('**/api/mentors/colleges', route => route.abort())
  await page.goto('/submit')
  await expect(page.getByRole('status')).toContainText('请手动填写')
  await page.locator('input#college').fill('其他学院')
  await expect(page.locator('input#college')).toHaveValue('其他学院')
})

for (const width of [320, 768, 1280]) {
  test(`college filter preserves deep links and resets at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 720 })
    await mockChatIdentity(page)
    await page.route('**/api/mentors?*', route => reply(route, { items: [], total: 0, page: 1, page_size: 20 }))
    await page.goto('/mentors?college=旧学院&tag=NLP')
    await page.locator('.college-filter summary').click()
    const select = page.getByRole('combobox', { name: '学院' })
    await expect(select).toHaveValue('旧学院')
    await select.selectOption('测试学院')
    await expect.poll(() => new URL(page.url()).searchParams.get('college')).toBe('测试学院')
    expect(new URL(page.url()).searchParams.get('tag')).toBe('NLP')
    await page.goBack()
    await expect(select).toHaveValue('旧学院')
    await select.selectOption('')
    await expect.poll(() => new URL(page.url()).searchParams.has('college')).toBe(false)
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
  })
}

test('键盘选择学院和手填入口', async ({ page }) => {
  await mockChatIdentity(page)
  // 用英文首字母触发原生 select 的键盘查找，无需系统输入法。
  await page.route('**/api/mentors/colleges', route => reply(route, { items: [{ name: 'A学院' }, { name: 'B学院' }] }))
  await page.route('**/api/mentors?*', route => reply(route, { items: [], total: 0, page: 1, page_size: 20 }))
  await page.goto('/mentors')
  await page.locator('.college-filter summary').press('Enter')
  const filter = page.getByRole('combobox', { name: '学院' })
  await expect(filter).toBeEnabled()
  await page.keyboard.press('Tab')
  await expect(filter).toBeFocused()
  await page.keyboard.press('b')
  await expect.poll(() => new URL(page.url()).searchParams.get('college')).toBe('B学院')
  await page.goto('/submit')
  const field = page.getByRole('combobox', { name: '学院' })
  await expect(field).toBeEnabled()
  await field.press('a')
  await expect(field).toHaveValue('A学院')
  await field.selectOption({ label: '其他（手动填写）' })
  await page.keyboard.press('Tab')
  await expect(page.getByLabel('手动填写学院')).toBeFocused()
})
