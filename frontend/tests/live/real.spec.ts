import { expect, test } from '@playwright/test'

test('real mentor browsing and form submission reach the running backend and database', async ({ page, request }) => {
  await page.goto('/mentors')
  await expect(page.getByText('样例模式', { exact: false })).toHaveCount(0)
  await expect(page.getByRole('link', { name: /查看档案/ }).first()).toBeVisible()
  await page.screenshot({ path: '../docs/deliverables/phase2/issue-30/screenshots/real-mentors.png', fullPage: true })
  await page.getByRole('link', { name: /查看档案/ }).first().click()
  await expect(page.getByRole('heading', { name: '研究方向', exact: true })).toBeVisible()
  await page.screenshot({ path: '../docs/deliverables/phase2/issue-30/screenshots/real-detail.png', fullPage: true })
  await page.goto('/submit')
  const name = `虚构浏览器联调-${Date.now()}`
  await page.getByLabel('姓名', { exact: false }).fill(name)
  await page.getByLabel('职称', { exact: false }).fill('教授')
  await page.locator('select#college').selectOption({ label: '其他（手动填写）' })
  await page.locator('#manual-college').fill('信息科学技术学院')
  await page.locator('#research_directions').selectOption(['人工智能'])
  const posted = page.waitForResponse(response => response.request().method() === 'POST' && response.url().endsWith('/api/mentors'))
  await page.getByRole('button', { name: '提交并等待审核' }).click()
  const result = await posted
  expect(result.status()).toBe(201)
  const id = (await result.json()).data.id
  try {
    await expect(page.getByRole('status')).toContainText(`条目编号：${id}`)
    const stored = await request.get(`/api/review/${id}`)
    const detail = (await stored.json()).data
    expect(detail.item.name).toBe(name)
    expect(detail.item.status).toBe('pending')
    expect(detail.review_records.map((record: { decision: string }) => record.decision)).toEqual(['submit'])
    await page.screenshot({ path: '../docs/deliverables/phase2/issue-30/screenshots/real-submission.png', fullPage: true })
  } finally {
    await request.post(`/api/review/${id}/reject`, { data: { reason: '浏览器联调结束' } })
  }
})
