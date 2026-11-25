import { afterEach, expect, test, vi } from 'vitest'
import { fetchMentors, submitMentor } from '../../src/api/mentors'
import { streamChat } from '../../src/api/chat'

async function loginTestUser() {
  const { acceptVerifiedLogin } =
    await import('../../src/auth/useAuth')

  acceptVerifiedLogin({
    user: {
      id: 'test-chat-user',
      email: 'testchat@stu.pku.edu.cn',
      display_name: '聊天测试用户',
    },
    expires_at: '2099-01-01T00:00:00Z',
  })
}

afterEach(() => { vi.unstubAllGlobals(); vi.unstubAllEnvs(); vi.useRealTimers() })

test('mentor filters preserve repeated multi-select values and JSON request headers', async () => {
  let captured: URL | undefined
  vi.stubEnv('VITE_API_BASE_URL', 'http://example.test/')
  vi.stubGlobal('fetch', vi.fn(async (url, init) => {
    captured = new URL(url)
    expect(init.headers.get('Accept')).toBe('application/json')
    return new Response(JSON.stringify({ code: 0, message: 'ok', data: { items: [], total: 0, page: 2, page_size: 20 } }))
  }))
  const data = await fetchMentors({ page: 2, college: '信息', researchDirection: ['人工智能', '理论'], tag: ['NLP', '硬件'] })
  expect(data.page).toBe(2)
  expect(captured!.pathname).toBe('/api/mentors')
  expect(captured!.searchParams.getAll('research_direction')).toEqual(['人工智能', '理论'])
  expect(captured!.searchParams.getAll('tag')).toEqual(['NLP', '硬件'])
})

test('the chat adapter sends one JSON request and delivers the complete reply with references', async () => {
  const reply = { session_id: 'backend-issued-key', reply: '完整回答', references: [{ mentor_id: 12, mentor_name: '虚构导师', field: 'topics', snippet: '课题', url: '/mentors/12', reason: '命中课题字段' }], no_relevant_info: false }
  vi.stubEnv('MODE', 'test')
  vi.stubGlobal('fetch', vi.fn(async (url, init) => {
    expect(url).toBe('/api/chat')
    expect(init.headers.get('Accept')).toBe('application/json')
    expect(JSON.parse(init.body)).toEqual({ message: '问题' })
    return new Response(JSON.stringify({ code: 0, message: 'ok', data: reply }))
  }))
  const onDelta = vi.fn()
  const onReferences = vi.fn()
  await loginTestUser()
  await streamChat({ message: '问题', sessionId: '', history: [{ role: 'user', content: '不再发送旧历史' }], signal: new AbortController().signal, handlers: { onDelta, onReferences } })
  expect(onDelta.mock.calls).toEqual([['完整回答']])
  expect(onReferences).toHaveBeenCalledWith(reply.references, false)
})

test('submission and chat use their respective timeout budgets without automatically resending', async () => {
  vi.useFakeTimers()
  const fetch = vi.fn((_url, init) => new Promise((_resolve, reject) => {
    init.signal.addEventListener('abort', () => reject(new DOMException('aborted', 'AbortError')))
  }))
  vi.stubGlobal('fetch', fetch)
  await loginTestUser()
  const submit = expect(submitMentor({ name: '虚构导师', title: '教授', college: '测试学院', research_directions: ['人工智能'] })).rejects.toMatchObject({ kind: 'timeout' })
  await vi.advanceTimersByTimeAsync(30_000)
  await submit
  let settled = false
    const { requestChat } = await import('../../src/api/chat')

    await loginTestUser()

    const chat = requestChat({ message: '问题' })
      .catch(error => {
        settled = true
        throw error
      })

  const result = expect(chat).rejects.toMatchObject({ kind: 'timeout' })
  await vi.advanceTimersByTimeAsync(119_999)
  expect(settled).toBe(false)
  await vi.advanceTimersByTimeAsync(1)
  await result
  expect(fetch).toHaveBeenCalledTimes(2)
})
