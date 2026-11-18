
import { expect, test } from 'vitest'
import { sampleRequest } from '../../src/api/sample'

test('样例登录、身份查询和退出形成闭环', async () => {
  const email = 'p3f2sample@stu.pku.edu.cn'

  // 初始状态：没有登录
  const beforeLogin = await sampleRequest(
    '/api/auth/me',
    { method: 'GET' },
  )
  expect(beforeLogin.status).toBe(401)

  // 申请样例验证码
  const sendResult = await sampleRequest(
    '/api/auth/email-code',
    {
      method: 'POST',
      body: JSON.stringify({ email }),
    },
  )
  expect(sendResult.status).toBe(200)

  // 使用 sample 模式约定的验证码登录
  const loginResult = await sampleRequest(
    '/api/auth/login',
    {
      method: 'POST',
      body: JSON.stringify({
        email,
        code: '246810',
      }),
    },
  )
  expect(loginResult.status).toBe(200)

  // 登录后 /me 应该返回同一个用户
  const current = await sampleRequest(
    '/api/auth/me',
    { method: 'GET' },
  )

  expect(current.status).toBe(200)

  const result = await current.json()
  expect(result.data.user.email).toBe(email)

  // 退出当前样例账号
  const logout = await sampleRequest(
    '/api/auth/logout',
    { method: 'POST' },
  )
  expect(logout.status).toBe(200)

  // 退出后不应继续识别为已登录
  const afterLogout = await sampleRequest(
    '/api/auth/me',
    { method: 'GET' },
  )
  expect(afterLogout.status).toBe(401)
})
