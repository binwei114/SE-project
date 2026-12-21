import { expect, test } from '@playwright/test'
import { mockChatIdentity } from './helpers/chatBrowser'

for (const width of [320, 768, 1280]) {
  test(`public and private navigation at ${width}px`, async ({ page }, info) => {
    await page.setViewportSize({ width, height: 720 })
    await page.route('**/api/auth/me', route => route.fulfill({
      status: 401, json: { code: 401, message: '请登录', data: null },
    }))
    await page.route('**/api/mentors/12', route => route.fulfill({
      status: 404, json: { code: 404, message: '不存在', data: null },
    }))
    await page.goto('/mentors/12')
    const sidebar = page.locator('.sidebar')
    const menu = page.getByRole('button', { name: '打开侧边栏' })
    if (width <= 860) await menu.click()
    await expect(sidebar.getByRole('link')).toHaveText(['导师探索', '登录'])
    await expect(sidebar.locator('[aria-current=page]')).toHaveText('导师探索')
    await expect(sidebar.getByText('登录')).toHaveAttribute('href', /returnTo=/)
    await expect(page.locator('.site-header')).toHaveCount(0)
    if (width <= 860) {
      await page.keyboard.press('Escape')
      await expect(menu).toBeFocused()
    }
    await mockChatIdentity(page)
    await page.goto('/submit')
    if (width <= 860) await menu.click()
    await expect(sidebar.locator('[aria-current=page]')).toHaveText('提交导师资料')
    await expect(sidebar.locator('.history')).toBeHidden()
    await expect(page.locator('a[href="/submit"]')).toHaveCount(1)
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
    await page.screenshot({ path: info.outputPath('navigation.png') })
  })
}
