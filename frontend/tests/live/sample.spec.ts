import { expect, test } from '@playwright/test'

test('sample mode visibly discloses its data and never calls the backend', async ({ page }) => {
  let apiRequests = 0
  page.on('request', request => { if (new URL(request.url()).pathname.startsWith('/api/')) apiRequests++ })
  await page.goto('/mentors')
  await expect(page.getByRole('status')).toContainText('样例模式')
  await expect(page.getByRole('link', { name: /查看档案/ }).first()).toBeVisible()
  await page.getByRole('link', { name: /查看档案/ }).first().click()
  await expect(page.getByRole('heading', { name: '研究方向', exact: true })).toBeVisible()
  await page.goto('/submit')
  await page.getByLabel('姓名', { exact: false }).fill('虚构样例测试')
  await page.getByLabel('职称', { exact: false }).fill('教授')
  await page.locator('select#college').selectOption({ label: '其他（手动填写）' })
  await page.locator('#manual-college').fill('测试学院')
  await page.locator('#research_directions').selectOption(['人工智能'])
  await page.getByRole('button', { name: '提交并等待审核' }).click()
  await expect(page.getByText('样例模式：仅展示待审回执，资料不入库')).toBeVisible()
  expect(apiRequests).toBe(0)
})
