import { expect, test } from '@playwright/test'

test('a guest favorite action enters login and keeps the mentor page as the return target', async ({ page }) => {
  await page.route('**/api/auth/me', route => route.fulfill({
    status: 401,
    contentType: 'application/json',
    body: JSON.stringify({ code: 401, message: '登录已失效，请重新登录', data: {} }),
  }))
  await page.route('**/api/mentors/3', route => route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify({
      code: 0,
      message: 'ok',
      data: {
        id: 3, name: '游客导师', title: '教授', college: '测试学院', major: '', research_directions: ['人工智能'],
        topics: [], description: '公开简介', homepage_url: '', papers: [], tags: [], status: 'approved',
        created_by: 'seed', created_at: '2026-12-01T00:00:00Z', updated_at: '2026-12-01T00:00:00Z',
      },
    }),
  }))
  await page.goto('/mentors/3')
  await page.getByRole('button', { name: '收藏' }).click()
  await expect(page).toHaveURL(/\/login\?returnTo=(?:\/|%2F)mentors(?:\/|%2F)3$/)
})
