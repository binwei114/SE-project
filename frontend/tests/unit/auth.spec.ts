import { afterEach, expect, test, vi } from 'vitest'
import { ApiError, request } from '../../src/api/request'
import { loginWithCode, normalizeCampusEmail, resolveReturnTo, retryAfterSeconds, sendEmailCode } from '../../src/auth'

afterEach(() => { vi.unstubAllGlobals() })

test('campus email normalization accepts only the two exact domains', () => {
  expect(normalizeCampusEmail('  Student@STU.pku.edu.cn ')).toBe('student@stu.pku.edu.cn')
  expect(normalizeCampusEmail('teacher@pku.edu.cn')).toBe('teacher@pku.edu.cn')
  expect(normalizeCampusEmail('a.b+tag@pku.edu.cn')).toBe('a.b+tag@pku.edu.cn')
  for (const invalid of ['stu@stu.pku.edu.cn.evil.com', 'a@cs.pku.edu.cn', 'a@notpku.edu.cn', 'a@pku.edu.cn.cn', '姓名 <a@pku.edu.cn>', 'a@@pku.edu.cn', '.a@pku.edu.cn', 'a.@pku.edu.cn', 'a..b@pku.edu.cn', '']) {
    expect(normalizeCampusEmail(invalid), invalid).toBeNull()
  }
})

test.each([
  ['/submit', '/submit'],
  ['/interests?other=1#fragment', '/interests'],
  ['/interests/child', '/'],
  ['/mentors?page=2&college=计算机学院&unknown=1', '/mentors?page=2&college=%E8%AE%A1%E7%AE%97%E6%9C%BA%E5%AD%A6%E9%99%A2'],
  ['/mentors/12?returnTo=/mentors%3Fpage%3D2', '/mentors/12?returnTo=%2Fmentors%3Fpage%3D2'],
  ['https://evil.example/mentors', '/'],
  ['//evil.example', '/'],
  ['/\\evil.example', '/'],
  ['/%2F%2Fevil.example', '/'],
  ['/login?returnTo=/submit', '/'],
  ['/mentors/../login', '/'],
  ['/mentors/0', '/'],
  [null, '/'],
])('return target %j resolves to %s', (input, expected) => {
  expect(resolveReturnTo(input)).toBe(expected)
})

test('send keeps the server wait and a failed send is not turned into success', async () => {
  const fetch = vi.fn()
    .mockResolvedValueOnce(new Response(JSON.stringify({ code: 0, message: 'ok', data: { retry_after_seconds: 17 } })))
    .mockResolvedValueOnce(new Response(JSON.stringify({ code: 503, message: '验证码发送失败，请稍后重试', data: { retry_after_seconds: 9 } }), { status: 503 }))
  vi.stubGlobal('fetch', fetch)
  await expect(sendEmailCode('a@pku.edu.cn')).resolves.toEqual({ retry_after_seconds: 17 })
  await expect(sendEmailCode('a@pku.edu.cn')).rejects.toMatchObject({ status: 503, message: '验证码发送失败，请稍后重试' })
  expect(fetch).toHaveBeenCalledTimes(2)
})

test('login preserves a leading zero and surfaces the unified error data', async () => {
  const fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify({
    code: 0,
    message: 'ok',
    data: { user: { id: 'user-1', email: 'a@pku.edu.cn', display_name: '北大用户' }, expires_at: '2026-11-18T00:00:00Z' },
  })))
  vi.stubGlobal('fetch', fetch)
  const identity = await loginWithCode('a@pku.edu.cn', '012345')
  expect(identity.user.email).toBe('a@pku.edu.cn')
  expect(JSON.parse(String(fetch.mock.calls[0]?.[1].body))).toEqual({ email: 'a@pku.edu.cn', code: '012345' })

  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ code: 429, message: '请求过于频繁，请稍后重试', data: { retry_after_seconds: 42 } }), { status: 429 })))
  const error = await request('/api/auth/email-code', { method: 'POST', body: '{}' }).catch(reason => reason)
  expect(error).toBeInstanceOf(ApiError)
  expect(retryAfterSeconds(error)).toBe(42)
})
