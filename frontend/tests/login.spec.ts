import { expect, test, type Page } from '@playwright/test'

async function openLogin(page: Page) {
  await page.goto('/login?returnTo=/mentors/12')
  await expect(page.getByRole('heading', { name: '登录' })).toBeVisible()
}

test('invalid email, server failure, and a late response stay on the form', async ({ page }) => {
  await openLogin(page)
  await page.getByLabel('北大邮箱').fill('student@example.com')
  await page.getByRole('button', { name: '获取验证码' }).click()
  await expect(page.getByRole('alert')).toHaveText('请输入有效的北大邮箱')

  let release: (() => void) | undefined
  const pending = new Promise<void>(resolve => { release = resolve })
  await page.route('**/api/auth/email-code', async route => {
    const body = route.request().postDataJSON() as { email: string }
    if (body.email === 'old@pku.edu.cn') {
      await pending
      if (route.request().frame().isDetached()) return
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ code: 0, message: 'ok', data: { retry_after_seconds: 60 } }) }).catch(() => undefined)
      return
    }
    await route.fulfill({ status: 503, contentType: 'application/json', body: JSON.stringify({ code: 503, message: '验证码发送失败，请稍后重试', data: { retry_after_seconds: 8 } }) })
  })

  await page.getByLabel('北大邮箱').fill('new@pku.edu.cn')
  await page.getByRole('button', { name: '获取验证码' }).click()
  await expect(page.getByRole('alert')).toContainText('验证码发送失败，请稍后重试')
  await expect(page.getByRole('alert')).not.toContainText('请查收')
  await expect(page.getByRole('button', { name: /秒后可重新获取/ })).toBeDisabled()

  await page.getByLabel('北大邮箱').fill('old@pku.edu.cn')
  await page.getByLabel('验证码').fill('012345')
  const started = page.waitForRequest(req => req.url().includes('/api/auth/email-code') && (req.postData() ?? '').includes('old@pku.edu.cn'))
  await page.getByRole('button', { name: '获取验证码' }).click()
  await started
  await page.getByLabel('北大邮箱').fill('other@stu.pku.edu.cn')
  release?.()
  await expect(page.getByLabel('验证码')).toHaveValue('')
  await expect(page.getByText('请查收')).toHaveCount(0)
})

test('a confirmed login returns to the allowlisted page and keeps a wrong code editable', async ({ page }) => {
  await page.route('**/api/auth/email-code', async route => {
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ code: 0, message: 'ok', data: { retry_after_seconds: 60 } }) })
  })
  await page.route('**/api/auth/login', async route => {
    const body = route.request().postDataJSON() as { code: string }
    if (body.code !== '012345') {
      await route.fulfill({ status: 400, contentType: 'application/json', body: JSON.stringify({ code: 400, message: '验证码错误或已失效', data: {} }) })
      return
    }
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ code: 0, message: 'ok', data: { user: { id: 'user-1', email: 'student@stu.pku.edu.cn', display_name: '北大用户' }, expires_at: '2026-11-19T00:00:00Z' } }) })
  })
  await openLogin(page)
  await page.getByLabel('北大邮箱').fill(' Student@STU.pku.edu.cn ')
  await page.getByLabel('验证码').fill('000000')
  await page.getByRole('button', { name: '登录', exact: true }).click()
  await expect(page.getByRole('alert')).toHaveText('验证码错误或已失效')
  await expect(page.getByLabel('验证码')).toHaveValue('000000')
  await expect(page.getByLabel('北大邮箱')).toHaveValue('Student@STU.pku.edu.cn')

  await page.getByLabel('验证码').fill('012345')
  await page.getByLabel('验证码').press('Enter')
  await expect(page).toHaveURL(/\/mentors\/12$/)
  expect(page.url()).not.toContain('012345')
})

test('login controls remain usable on a narrow screen', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await openLogin(page)
  const email = page.getByLabel('北大邮箱')
  const code = page.getByLabel('验证码')
  const login = page.getByRole('button', { name: '登录', exact: true })
  await expect(email).toBeVisible()
  await expect(code).toBeVisible()
  await expect(login).toBeVisible()
  await email.focus()
  await expect(email).toBeFocused()
  await page.keyboard.type('a@pku.edu.cn')
  await page.keyboard.press('Tab')
  await expect(page.getByRole('button', { name: '获取验证码' })).toBeFocused()
})
