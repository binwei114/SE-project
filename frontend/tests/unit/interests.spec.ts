/** @vitest-environment jsdom */

import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { createApp, effectScope, nextTick, type App } from 'vue'
import { requestInterests } from '../../src/api/interests'
import { chatSseBody } from '../helpers/chatSse'
import { acceptVerifiedLogin, useAuth } from '../../src/auth/useAuth'
import { useAuthNavigation } from '../../src/auth/useAuthNavigation'
import { useChatSession } from '../../src/composables/useChatSession'
import InterestSuggestionReview from '../../src/components/InterestSuggestionReview.vue'
import InterestsView from '../../src/views/InterestsView.vue'

const FIRST = '人工智能'
const SECOND = '计算机体系结构与工程'
const THIRD = '人机交互'
let root: HTMLElement
let app: App | undefined

function signIn(user: string) {
  acceptVerifiedLogin({
    user: { id: user, email: `${user}@stu.pku.edu.cn`, display_name: user },
    expires_at: '2099-01-01T00:00:00Z',
  })
}

function response(tags: string[], etag = '"profile"') {
  return new Response(JSON.stringify({ code: 0, message: 'ok', data: { tags } }), {
    headers: { ETag: etag },
  })
}

function failure(status: number, message: string) {
  return new Response(JSON.stringify({ code: status, message, data: {} }), { status })
}

function button(label: string) {
  const match = [...root.querySelectorAll('button')].find(el => el.textContent?.trim() === label)
  if (!match) throw new Error(`找不到按钮 ${label}`)
  return match
}

function option(tag: string) {
  const match = [...root.querySelectorAll<HTMLInputElement>('input')].find(el => el.value === tag)
  if (!match) throw new Error(`找不到标签 ${tag}`)
  return match
}

function mount(component: typeof InterestsView | typeof InterestSuggestionReview, props = {}) {
  app = createApp(component, props)
  app.mount(root)
}

beforeEach(() => {
  root = document.createElement('div')
  document.body.append(root)
  signIn('interests-a')
})

afterEach(() => {
  app?.unmount()
  app = undefined
  root.remove()
  vi.unstubAllGlobals()
})

test('管理页用服务端回包恢复、编辑和清空兴趣', async () => {
  const fetch = vi.fn()
    .mockResolvedValueOnce(response([FIRST]))
    .mockResolvedValueOnce(response([SECOND]))
    .mockResolvedValueOnce(response([]))
  vi.stubGlobal('fetch', fetch)
  mount(InterestsView)

  await vi.waitFor(() => expect(option(FIRST).checked).toBe(true))
  expect(button('保存兴趣').disabled).toBe(true)
  option(FIRST).click()
  await nextTick()
  option(SECOND).click()
  await nextTick()
  button('保存兴趣').click()
  await vi.waitFor(() => expect(root.textContent).toContain('兴趣已保存'))
  expect(option(SECOND).checked).toBe(true)

  button('清空兴趣').click()
  await vi.waitFor(() => expect(root.textContent).toContain('兴趣已清空'))
  expect(option(SECOND).checked).toBe(false)
  expect(fetch.mock.calls.slice(1).map(([, init]) => [
    init.method, JSON.parse(init.body), init.credentials,
  ])).toEqual([
    ['PUT', { tags: [SECOND] }, 'same-origin'],
    ['PUT', { tags: [] }, 'same-origin'],
  ])
})

test('候选勾选仅更新预览，显式确认才保存，失败后可重试', async () => {
  const fetch = vi.fn()
    .mockResolvedValueOnce(response([FIRST]))
    .mockResolvedValueOnce(new Response(
      JSON.stringify({ code: 503, message: '服务暂时不可用，请稍后重试', data: {} }),
      { status: 503 },
    ))
    .mockResolvedValueOnce(response([FIRST, SECOND]))
  vi.stubGlobal('fetch', fetch)
  const closed = vi.fn()
  mount(InterestSuggestionReview, { suggestions: [SECOND, THIRD], onClose: closed })

  await vi.waitFor(() => expect(option(SECOND).checked).toBe(false))
  expect(button('确认保存').disabled).toBe(true)
  option(SECOND).click()
  await nextTick()
  expect(root.textContent).toContain(`保存后的兴趣：${FIRST}、${SECOND}`)
  expect(fetch).toHaveBeenCalledTimes(1)
  button('取消').click()
  expect(closed).toHaveBeenCalledOnce()
  expect(fetch).toHaveBeenCalledTimes(1)

  button('确认保存').click()
  await vi.waitFor(() => expect(root.querySelector('[role="alert"]')?.textContent)
    .toContain('服务暂时不可用'))
  expect(option(SECOND).checked).toBe(true)
  button('确认保存').click()
  await vi.waitFor(() => expect(root.textContent).toContain('已保存选中的兴趣。'))
  expect(fetch.mock.calls.slice(1).map(([, init]) => JSON.parse(init.body)))
    .toEqual([{ tags: [FIRST, SECOND] }, { tags: [FIRST, SECOND] }])
})

test('候选确认遇到另一窗口的更新时先展示新快照，再等待用户确认', async () => {
  const fetch = vi.fn()
    .mockResolvedValueOnce(response([FIRST], '"old"'))
    .mockResolvedValueOnce(failure(412, '兴趣已在其他窗口变更，请重新确认'))
    .mockResolvedValueOnce(response([THIRD], '"current"'))
    .mockResolvedValueOnce(response([THIRD, SECOND], '"saved"'))
  vi.stubGlobal('fetch', fetch)
  mount(InterestSuggestionReview, { suggestions: [SECOND] })

  await vi.waitFor(() => expect(option(SECOND).checked).toBe(false))
  option(SECOND).click()
  await nextTick()
  button('确认保存').click()
  await vi.waitFor(() => expect(root.textContent).toContain(
    `保存后的兴趣：${THIRD}、${SECOND}`,
  ))
  expect(root.textContent).toContain('兴趣已在其他窗口变更，请重新确认')
  expect(fetch).toHaveBeenCalledTimes(3)
  expect(fetch.mock.calls[1][1].headers.get('If-Match')).toBe('"old"')

  button('确认保存').click()
  await vi.waitFor(() => expect(root.textContent).toContain('已保存选中的兴趣。'))
  expect(fetch.mock.calls[3][1].headers.get('If-Match')).toBe('"current"')
  expect(JSON.parse(fetch.mock.calls[3][1].body)).toEqual({ tags: [THIRD, SECOND] })
})

test('兴趣页可重试读取，保存失败后保留草稿并可重试', async () => {
  const fetch = vi.fn()
    .mockResolvedValueOnce(failure(503, '读取失败'))
    .mockResolvedValueOnce(response([FIRST]))
    .mockResolvedValueOnce(failure(503, '保存失败'))
    .mockResolvedValueOnce(response([FIRST, SECOND]))
  vi.stubGlobal('fetch', fetch)
  mount(InterestsView)

  await vi.waitFor(() => expect(root.textContent).toContain('读取失败'))
  button('重试读取').click()
  await vi.waitFor(() => expect(option(FIRST).checked).toBe(true))

  option(SECOND).click()
  await nextTick()
  button('保存兴趣').click()
  await vi.waitFor(() => expect(root.textContent).toContain('保存失败'))
  expect(option(SECOND).checked).toBe(true)
  button('保存兴趣').click()
  await vi.waitFor(() => expect(root.textContent).toContain('兴趣已保存'))
  expect(fetch.mock.calls.slice(2).map(([, init]) => JSON.parse(init.body)))
    .toEqual([{ tags: [FIRST, SECOND] }, { tags: [FIRST, SECOND] }])
})

test('兴趣页 GET 401 使当前身份失效并保留登录回跳路径', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(failure(401, '登录失效')))
  const router = { replace: vi.fn().mockResolvedValue(undefined) }
  const auth = useAuth()
  const scope = effectScope()
  scope.run(() => useAuthNavigation({
    name: 'interests', fullPath: '/interests', meta: { requiresAuth: true }, query: {},
  }, router, auth))
  try {
    mount(InterestsView)
    await vi.waitFor(() => {
      expect(auth.status.value).toBe('guest')
      expect(router.replace).toHaveBeenCalledWith(expect.objectContaining({
        name: 'login',
        query: { returnTo: '/interests' },
      }))
    })
  } finally {
    scope.stop()
  }
})

test('兴趣页仍挂载时换号会退出旧画像并提示重新进入', async () => {
  let resolveOld!: (result: Response) => void
  vi.stubGlobal('fetch', vi.fn(() => new Promise<Response>(resolve => { resolveOld = resolve })))
  mount(InterestsView)
  signIn('interests-b')
  resolveOld(response([FIRST]))
  await vi.waitFor(() => expect(root.textContent).toContain('账号已切换，请重新进入页面'))
  expect(button('重新进入页面').disabled).toBe(false)
  expect(root.querySelector('form')).toBeNull()
})

test('换号后旧画像响应不能交给新账号', async () => {
  let resolveOld!: (result: Response) => void
  vi.stubGlobal('fetch', vi.fn(() => new Promise<Response>(resolve => { resolveOld = resolve })))
  const previous = requestInterests()
  signIn('interests-b')
  resolveOld(response([FIRST]))
  await expect(previous).rejects.toMatchObject({ name: 'AbortError' })
})


test('聊天保留引用并继续回传会话，候选字段可缺省或含重复值', async () => {
  const references = [{
    mentor_id: 1,
    mentor_name: '测试导师',
    field: 'research_directions',
    snippet: FIRST,
    url: '/mentors/1',
    reason: '匹配研究方向',
  }]
  const chatResponse = (additional = {}) => new Response(
    chatSseBody({
      session_id: 'profile-chat',
      reply: '回答',
      references,
      no_relevant_info: false,
      ...additional,
    }),
    {
      headers: {
        'Content-Type': 'text/event-stream; charset=utf-8',
      },
    },
  )
  const fetch = vi.fn()
    .mockResolvedValueOnce(chatResponse())
    .mockResolvedValueOnce(chatResponse({ interest_suggestions: [FIRST, '未知标签', FIRST] }))
  vi.stubGlobal('fetch', fetch)

  const chat = useChatSession()
  chat.startNew()
  await chat.send('有哪些导师？')
  expect(chat.messages.value.at(-1)).toMatchObject({ content: '回答', references })
  expect(chat.messages.value.at(-1)?.interestSuggestions).toBeUndefined()
  await chat.send('我对人工智能感兴趣')
  expect(chat.messages.value.at(-1)?.interestSuggestions).toEqual([FIRST])
  expect(JSON.parse(fetch.mock.calls[1][1].body).session_id).toBe('profile-chat')
  expect(fetch.mock.calls.map(([path]) => path)).toEqual(['/api/chat/stream', '/api/chat/stream'])
})
