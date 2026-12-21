import { afterEach, expect, test, vi } from 'vitest'
import { fetchMentor, fetchMentors, submitMentor } from '../../src/api/mentors'
import { requestChat } from '../../src/api/chat'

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

afterEach(() => { vi.unstubAllEnvs(); vi.unstubAllGlobals() })

test('explicit sample mode lists fictional mentors without using the real network', async () => {
  vi.stubEnv('MODE', 'sample')
  const fetch = vi.fn().mockRejectedValue(new TypeError('offline'))
  vi.stubGlobal('fetch', fetch)
  const page = await fetchMentors({ pageSize: 2 })
  expect(page.items).toHaveLength(2)
  expect(page.total).toBe(13)
  expect(fetch).not.toHaveBeenCalled()
})

test('sample list and detail share stable numeric mentor IDs', async () => {
  vi.stubEnv('MODE', 'sample')
  const page = await fetchMentors({ researchDirection: ['计算机体系结构与工程'] })
  expect(page.items.map(item => item.id)).toContain(12)
  const detail = await fetchMentor(12)
  expect(detail.name).toBe(page.items.find(item => item.id === 12)!.name)
  await expect(fetchMentor(999999)).rejects.toMatchObject({ status: 404 })
})

test('sample submission is explicitly not stored or published', async () => {
  vi.stubEnv('MODE', 'sample')
  const before = await fetchMentors()
  await loginTestUser()
  const submitted = await submitMentor({ name: '虚构样例提交', title: '教授', college: '测试学院', research_directions: ['人工智能'] })
  expect(submitted.status).toBe('pending')
  expect(submitted.message).toContain('不入库')
  expect((await fetchMentors()).total).toBe(before.total)
  await expect(fetchMentor(submitted.id)).rejects.toMatchObject({ status: 404 })
})

test('sample chat cites the same numeric mentor records and returns complete JSON', async () => {
  vi.stubEnv('MODE', 'sample')
  await loginTestUser()
  const answer = await requestChat({ message: '计算机体系结构与工程' })
  expect(answer.references.some(ref => ref.mentor_id === 12)).toBe(true)
  for (const ref of answer.references) expect((await fetchMentor(ref.mentor_id)).name).toBe(ref.mentor_name)
  const next = await requestChat({ message: '完全不相关的测试词', session_id: answer.session_id })
  expect(next.session_id).toBe(answer.session_id)
  expect(next.no_relevant_info).toBe(true)
  expect(next.references).toEqual([])
})

test('real mode reports a network failure instead of silently returning sample data', async () => {
  vi.stubEnv('MODE', 'development')
  const fetch = vi.fn().mockRejectedValue(new TypeError('offline'))
  vi.stubGlobal('fetch', fetch)
  await expect(fetchMentors()).rejects.toMatchObject({ kind: 'network' })
  expect(fetch).toHaveBeenCalledTimes(1)
})

test('P4-12-C sample guidance completes a confirmed multiple-choice turn', async () => {
  vi.stubEnv('MODE', 'sample')
  await loginTestUser()

  const {
    GUIDANCE_WELCOME_OPTIONS,
    GUIDANCE_EXPLORATION_OPTIONS,
    formatSelectedReply,
  } = await import('../../src/api/chatInteraction')

  const { requestChatStream } =
    await import('../../src/api/chat')

  const first = await requestChat({
    message: GUIDANCE_WELCOME_OPTIONS[0],
  })

  expect(first.session_id).toBeTruthy()
  expect(first.reply).toContain('样例模式')
  expect(first.references).toEqual([])
  expect(first.no_relevant_info).toBe(false)
  expect(first.reply_selection_mode).toBe('multiple')
  expect(first.suggested_replies).toEqual(
    [...GUIDANCE_EXPLORATION_OPTIONS],
  )

  const text = formatSelectedReply(
    first.suggested_replies!,
    [
      GUIDANCE_EXPLORATION_OPTIONS[2],
      GUIDANCE_EXPLORATION_OPTIONS[0],
    ],
    'multiple',
  )

  expect(text).toBe(
    '我选择：编程实现一个功能；分析数据或实验现象',
  )

  const onSession = vi.fn()
  const onDelta = vi.fn()

  const second = await requestChatStream(
    {
      message: text!,
      session_id: first.session_id,
    },
    new AbortController().signal,
    { onSession, onDelta },
  )

  expect(second.session_id).toBe(first.session_id)
  expect(onSession).toHaveBeenCalledWith(first.session_id)
  expect(onDelta).toHaveBeenCalledTimes(1)
  expect(onDelta.mock.calls[0][0]).toContain('样例模式')

  expect(second.no_relevant_info).toBe(false)
  expect(second.reply_selection_mode).toBe('single')
  expect(second.suggested_replies).toEqual([
    '想先了解具体研究问题',
    '看看这个方向的导师',
    '换个方向',
  ])
})

test.each([
  '跳过这个问题',
  '暂时不确定',
])('sample guidance accepts free text: %s', async text => {
  vi.stubEnv('MODE', 'sample')
  await loginTestUser()

  const first = await requestChat({
    message: '还不知道自己喜欢什么',
  })

  const next = await requestChat({
    message: text,
    session_id: first.session_id,
  })

  expect(next.session_id).toBe(first.session_id)
  expect(next.reply).toContain('样例模式')
  expect(next.reply.length).toBeGreaterThan(0)
  expect(next.no_relevant_info).toBe(false)
  expect(next.suggested_replies?.length).toBeGreaterThan(0)
})
