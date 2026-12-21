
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

test('样例模式支持修改显示名并按账号保留', async () => {
  const suffix = Date.now()
  const a = `sampledisplaya${suffix}@stu.pku.edu.cn`
  const b = `sampledisplayb${suffix}@stu.pku.edu.cn`

  async function signIn(email: string) {
    expect((await sampleRequest('/api/auth/email-code', {
      method: 'POST',
      body: JSON.stringify({ email }),
    })).status).toBe(200)
    expect((await sampleRequest('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, code: '246810' }),
    })).status).toBe(200)
  }

  async function currentName() {
    const current = await sampleRequest('/api/auth/me', { method: 'GET' })
    expect(current.status).toBe(200)
    return (await current.json()).data.user.display_name
  }

  try {
    await signIn(a)
    const updated = await sampleRequest('/api/me', {
      method: 'PATCH',
      body: JSON.stringify({ display_name: '  新显示名  ' }),
    })
    expect(updated.status).toBe(200)
    expect((await updated.json()).data.display_name).toBe('新显示名')
    expect(await currentName()).toBe('新显示名')

    const invalid = await sampleRequest('/api/me', {
      method: 'PATCH',
      body: JSON.stringify({ display_name: '' }),
    })
    expect(invalid.status).toBe(400)

    const malformed = await sampleRequest('/api/me', {
      method: 'PATCH',
      body: JSON.stringify({ display_name: '合法名', user_id: 'other' }),
    })
    expect(malformed.status).toBe(422)

    await signIn(b)
    expect(await currentName()).not.toBe('新显示名')

    await signIn(a)
    expect(await currentName()).toBe('新显示名')
  } finally {
    await sampleRequest('/api/auth/logout', { method: 'POST' })
  }
})

test('样例兴趣拒绝畸形请求，并按登录账号隔离读写', async () => {
  const path = '/api/me/interests'
  const post = (url: string, data: unknown) =>
    sampleRequest(url, { method: 'POST', body: JSON.stringify(data) })
  const put = (tags: string[]) =>
    sampleRequest(path, { method: 'PUT', body: JSON.stringify({ tags }) })
  const current = async () => (await (await sampleRequest(path, {})).json()).data.tags
  async function signIn(email: string) {
    expect((await post('/api/auth/email-code', { email })).status).toBe(200)
    expect((await post('/api/auth/login', { email, code: '246810' })).status).toBe(200)
  }
  const a = 'sampleinteresta@stu.pku.edu.cn'
  const b = 'sampleinterestb@stu.pku.edu.cn'

  try {
    await signIn(a)
    expect((await sampleRequest(path, { method: 'PUT', body: '{' })).status).toBe(422)
    expect((await put(Array(15).fill('人工智能'))).status).toBe(422)
    expect((await put([' 人工智能 ', '人工智能'])).status).toBe(200)
    expect(await current()).toEqual(['人工智能'])

    await signIn(b)
    expect(await current()).toEqual([])
    expect((await put(['人机交互'])).status).toBe(200)

    await signIn(a)
    expect(await current()).toEqual(['人工智能'])
  } finally {
    await sampleRequest('/api/auth/logout', { method: 'POST' })
  }
})
