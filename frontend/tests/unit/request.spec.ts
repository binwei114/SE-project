import { afterEach, expect, test, vi } from 'vitest'
import { ApiError, request } from '../../src/api/request'
import { fetchMentor } from '../../src/api/mentors'

afterEach(() => { vi.unstubAllGlobals(); vi.unstubAllEnvs(); vi.useRealTimers() })

test('a mentor retrieved through the business API is available to its caller', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ code: 0, message: 'ok', data: { id: 12, name: '虚构导师' } }))))
  const mentor = await fetchMentor(12)
  expect(mentor.name).toBe('虚构导师')
})

test('an already cancelled request never starts an HTTP operation', async () => {
  const controller = new AbortController()
  controller.abort()
  const fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify({ code: 0, message: 'ok', data: {} })))
  vi.stubGlobal('fetch', fetch)
  await expect(fetchMentor(12, controller.signal)).rejects.toMatchObject({ name: 'AbortError' })
  expect(fetch).not.toHaveBeenCalled()
})

test.each([400, 404, 410, 429, 503])('HTTP %i preserves the backend Chinese reason without resending', async (status) => {
  const fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify({ code: status, message: '后端提供的中文原因', data: {} }), { status }))
  vi.stubGlobal('fetch', fetch)
  await expect(request('/api/mentors')).rejects.toMatchObject({ status, code: status, kind: 'http', message: '后端提供的中文原因' })
  expect(fetch).toHaveBeenCalledTimes(1)
})

test('the timeout also covers a response whose JSON body never finishes', async () => {
  vi.useFakeTimers()
  vi.stubGlobal('fetch', vi.fn((_url, init) => Promise.resolve(new Response(new ReadableStream({
    start(body) {
      body.enqueue(new TextEncoder().encode('{"code":0,'))
      init.signal.addEventListener('abort', () => body.error(new DOMException('aborted', 'AbortError')))
    },
  })))))
  const result = expect(request('/api/mentors', { timeoutMs: 30 })).rejects.toMatchObject({ kind: 'timeout', message: '请求超时，暂时无法确认结果' })
  await vi.advanceTimersByTimeAsync(30)
  await result
  expect(vi.getTimerCount()).toBe(0)
})

test('network failures and malformed responses are distinct from server errors', async () => {
  vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('offline')))
  await expect(request('/api/mentors')).rejects.toMatchObject({ kind: 'network', status: 0 })
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('not JSON', { status: 502 })))
  await expect(request('/api/mentors')).rejects.toMatchObject({ kind: 'protocol', status: 502 })
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: 'bad input' }), { status: 422 })))
  await expect(request('/api/mentors')).rejects.toBeInstanceOf(ApiError)
})

test('a business failure inside HTTP 200 is still an error with both statuses preserved', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ code: 429, message: '后端限制了本次请求', data: {} }))))
  await expect(request('/api/chat')).rejects.toMatchObject({ status: 200, code: 429, kind: 'business', message: '后端限制了本次请求' })
})
