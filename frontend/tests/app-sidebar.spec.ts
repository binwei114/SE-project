import { expect, test, type Page, type Route } from '@playwright/test'
import { mockChatIdentity } from './helpers/chatBrowser'
import { mockEmptyChatHistory } from './helpers/chatHistoryBrowser'

const mentor = {
  id: 12, name: '测试导师', title: '教授', college: '测试学院', major: '计算机科学',
  research_directions: ['人工智能', '自然语言处理'], topics: ['文本分析'],
  description: '仅用于导航回归的虚构条目。', papers: [], tags: [], status: 'approved',
  homepage_url: 'https://example.com/profile', source_url: 'https://example.com/source',
}
const list = { items: [mentor], total: 1, page: 1, page_size: 20 }

function reply(route: Route, data: unknown, status = 200) {
  return route.fulfill({ status, json: { code: status === 200 ? 0 : status, message: 'test', data } })
}

test.beforeEach(async ({ page }) => {
  await page.route('**/api/mentors?*', route => reply(route, list))
  await page.route('**/api/mentors/12', route => reply(route, mentor))
})

async function checkWidth(page: Page) {
  for (const selector of ['html', 'main', '.sidebar']) {
    const overflow = await page.locator(selector).evaluate(el => el.scrollWidth - el.clientWidth)
    expect.soft(overflow, page.url() + ' ' + selector).toBeLessThanOrEqual(1)
  }
}

for (const width of [320, 768, 1280]) {
  test(`统一侧栏跨页面导航、详情高亮与滚动布局 ${width}px`, async ({ page }, testInfo) => {
    await page.setViewportSize({ width, height: 800 })
    await mockChatIdentity(page)
    await mockEmptyChatHistory(page)
    await page.route('**/api/me/favorites?*', route => reply(route, list))
    await page.route('**/api/me/favorites/12', route => reply(route, { is_favorite: true }))
    await page.route('**/api/me/submissions?*', route => reply(route, list))
    await page.route('**/api/me/submissions/12', route => reply(route, mentor))
    await page.route('**/api/me/interests', route => reply(route, { tags: [] }))

    const sidebar = page.locator('.sidebar')
    const menu = page.getByRole('button', { name: '打开侧边栏' })
    async function checkPage(current: string) {
      await expect(sidebar).toHaveCount(1)
      await expect(page.locator('.site-header, .explore-sidebar')).toHaveCount(0)
      await expect(page.locator('.history')).toHaveCount(current === '对话' ? 1 : 0)
      await checkWidth(page)
      if (width < 860) {
        await expect(sidebar).toBeHidden()
        await menu.press('Enter')
        await expect(sidebar.locator('.new-chat')).toBeFocused()
        await expect(sidebar.locator('.new-chat')).toHaveCSS('outline-style', 'solid')
      }
      await expect(sidebar.getByRole('button', { name: '修改显示名' })).toBeVisible()
      await expect(sidebar.locator('.brand')).toHaveText('未名研途')
      await expect(sidebar.locator('a[aria-current="page"]')).toHaveText(current)
      await expect(sidebar.getByRole('link')).toHaveText([
        '对话', '导师探索', '收藏与对比', '我的兴趣', '我的提交', '提交导师资料',
      ])
    }

    await page.goto('/mentors')
    await expect(page.locator('.mentor-row')).toBeVisible()
    await checkPage('导师探索')
    if (width < 860) {
      await page.keyboard.press('Escape')
      await expect(menu).toBeFocused()
    }
    await page.locator('.mentor-row').click()
    await expect(page.locator('.profile-facts')).toBeVisible()
    await expect(page.locator('.favorite-button')).toHaveText('已收藏')
    await page.screenshot({ path: testInfo.outputPath(`detail-${width}.png`), animations: 'disabled' })
    await checkPage('导师探索')

    for (const [title, selector] of [
      ['收藏与对比', '.favorite-list'],
      ['我的兴趣', '.direction-options'],
      ['提交导师资料', '.submit-form'],
      ['我的提交', '.mine-list'],
    ]) {
      await sidebar.getByRole('link', { name: title }).press('Enter')
      await expect(page.locator(selector)).toBeVisible()
      await checkPage(title)
    }
    if (width < 860) await page.keyboard.press('Escape')
    await page.locator('.mine-list a').click()
    await expect(page.locator('.detail-page h1')).toBeVisible()
    await checkPage('我的提交')
    await sidebar.locator('.new-chat').press('Enter')
    await expect(page.locator('.composer')).toBeVisible()
    await checkPage('对话')

    for (const path of ['/admin/review', '/test/hello', '/login', '/auth-unavailable']) {
      await page.goto(path)
      await expect(page.locator('main h1')).toBeVisible()
      await expect(sidebar).toHaveCount(1)
      await expect(sidebar.locator('.history, a[href="/admin/review"]')).toHaveCount(0)
      await checkWidth(page)
    }
  })
}

test('游客只看到公开入口，登录回跳保留详情路径和受保护目标', async ({ page }) => {
  await page.route('**/api/auth/me', route => reply(route, {}, 401))
  const sidebar = page.locator('.sidebar')
  await page.goto('/mentors')
  await expect(sidebar.getByRole('link')).toHaveText(['导师探索', '登录'])
  await expect(page.locator('a[href="/submit"], .new-chat, .history, .account-name')).toHaveCount(0)
  await page.goto('/mentors/12')
  await sidebar.getByRole('link', { name: '登录' }).click()
  await expect(page).toHaveURL(url => url.pathname === '/login' && url.searchParams.get('returnTo') === '/mentors/12')
  await sidebar.getByRole('link', { name: '登录' }).click()
  await expect(page).toHaveURL(url => url.searchParams.get('returnTo') === '/mentors/12')
  await page.setViewportSize({ width: 320, height: 640 })
  await page.goto('/compare')
  await expect(page).toHaveURL(url => url.pathname === '/login' && url.searchParams.get('returnTo') === '/compare')
  await checkWidth(page)
  const menu = page.getByRole('button', { name: '打开侧边栏' })
  await menu.press('Enter')
  await expect(sidebar.getByRole('link')).toHaveText(['导师探索', '登录'])
  await expect(sidebar.getByRole('link', { name: '导师探索' })).toBeFocused()
  await page.getByRole('button', { name: '关闭侧边栏' }).click({ position: { x: 310, y: 100 } })
  await expect(menu).toBeFocused()
  await menu.press('Enter')
  await page.setViewportSize({ width: 860, height: 640 })
  await expect(menu).toBeHidden()
  await expect(sidebar).toBeVisible()
  await expect(page.locator('.app-content')).not.toHaveAttribute('inert')
})

test('身份异常与退出失败隐藏私有导航，重试成功后显示登录', async ({ page }) => {
  const sidebar = page.locator('.sidebar')
  await page.route('**/api/auth/me', route => reply(route, {}, 503))
  await page.goto('/mentors')
  await expect(sidebar.getByRole('link')).toHaveText(['导师探索', '身份异常'])
  await mockChatIdentity(page)
  await page.reload()
  let attempt = 0
  await page.route('**/api/auth/logout', route => reply(route, {}, ++attempt === 1 ? 503 : 200))
  await sidebar.getByRole('button', { name: '退出登录' }).click()
  await expect(sidebar.getByRole('link')).toHaveText(['导师探索'])
  await expect(sidebar.locator('.account-name, .new-chat')).toHaveCount(0)
  await expect(page.locator('.auth-warning')).toBeVisible()
  await sidebar.getByRole('button', { name: '重试退出' }).click()
  await expect(sidebar.getByRole('link')).toHaveText(['导师探索', '登录'])
})
