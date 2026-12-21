/** @vitest-environment jsdom */

import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { createApp, nextTick, type App } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { acceptVerifiedLogin } from '../../src/auth/useAuth'
import { resolveReturnTo } from '../../src/auth/returnTo'
import CompareView from '../../src/views/CompareView.vue'
import MySubmissionDetailView from '../../src/views/MySubmissionDetailView.vue'
import MySubmissionsView from '../../src/views/MySubmissionsView.vue'
import type { MentorDto, OwnSubmission } from '../../src/api/types'

let root: HTMLElement
let app: App | undefined

function signIn(user: string) {
  acceptVerifiedLogin({
    user: { id: user, email: `${user}@stu.pku.edu.cn`, display_name: user },
    expires_at: '2099-01-01T00:00:00Z',
  })
}

function envelope(data: unknown, status = 200, message = 'ok') {
  return new Response(JSON.stringify({ code: status < 400 ? 0 : status, message, data }), { status })
}

function mentor(id: number, papers: MentorDto['papers'] = []): MentorDto {
  return {
    id, name: `导师${id}`, title: '教授', college: '测试学院', major: '', research_directions: id === 2 ? [] : ['人工智能'],
    topics: [], description: '', homepage_url: '', papers, tags: [], status: 'approved', created_by: 'seed',
    created_at: '2026-12-01T00:00:00Z', updated_at: '2026-12-01T00:00:00Z',
  }
}

function owned(name: string, status: OwnSubmission['status'], reason: string | null): OwnSubmission {
  return { ...mentor(4), name, status, created_by: 'owner', homepage_url: null, source_url: null, embedding_status: 'not_applicable', latest_rejection_reason: reason, research_directions: ['人工智能'] }
}

async function mount(component: object, path = '/') {
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/:pathMatch(.*)*', component: { template: '<div />' } }] })
  await router.push(path)
  app = createApp(component)
  app.use(router)
  app.mount(root)
  await router.isReady()
}

beforeEach(() => {
  root = document.createElement('div')
  document.body.append(root)
  signIn('owner-a')
})

afterEach(() => {
  app?.unmount()
  app = undefined
  root.remove()
  vi.unstubAllGlobals()
})

test('return targets accept the new private pages and reject login loops', () => {
  expect(resolveReturnTo('/compare')).toBe('/compare')
  expect(resolveReturnTo('/my-submissions')).toBe('/my-submissions')
  expect(resolveReturnTo('/my-submissions/15')).toBe('/my-submissions/15')
  expect(resolveReturnTo('https://evil.example/compare')).toBe('/')
})

test('empty favorites, a two and three person comparison, and a removed listing', async () => {
  const first = [mentor(1), mentor(2), mentor(3), mentor(4, [{ title: '一篇论文', url: 'https://example.com/paper' }])]
  const fetch = vi.fn()
    .mockResolvedValueOnce(envelope({ items: [], total: 0, page: 1, page_size: 100 }))
    .mockResolvedValueOnce(envelope({ items: first, total: 4, page: 1, page_size: 100 }))
    .mockResolvedValueOnce(envelope({ items: first.slice(0, 3), total: 3, page: 1, page_size: 100 }))
  vi.stubGlobal('fetch', fetch)
  await mount(CompareView)
  await vi.waitFor(() => expect(root.textContent).toContain('还没有可对比的公开收藏'))
  root.querySelector('button')?.dispatchEvent(new MouseEvent('click', { bubbles: true }))
  await vi.waitFor(() => expect(root.textContent).toContain('导师1'))
  expect(root.textContent).toContain('已选 0 位。请选择 2–3 位导师开始并排对比。')
  expect(root.textContent).not.toContain('再选择至少 1 位')
  const boxes = [...root.querySelectorAll<HTMLInputElement>('input[type="checkbox"]')]
  boxes[0].click(); boxes[1].click()
  await nextTick()
  expect(root.textContent).toContain('未提供')
  expect(root.textContent).toContain('已选 2 位。可以再选 1 位，或直接查看下方对比。')
  boxes[3].click()
  await nextTick()
  expect(boxes[2].disabled).toBe(true)
  boxes[2].click()
  expect(root.textContent).toContain('已选 3 位。已到 3 人上限。')
  const refresh = [...root.querySelectorAll('button')].find(button => button.textContent === '刷新收藏')
  refresh?.click()
  await vi.waitFor(() => expect(root.textContent).toContain('不再公开'))
  expect(root.textContent).not.toContain('导师4')
  expect(root.textContent).toContain('已选 2 位。可以再选 1 位，或直接查看下方对比。')
})

test('compare hint follows selection when a favorite is cancelled', async () => {
  const fetch = vi.fn()
    .mockResolvedValueOnce(envelope({ items: [mentor(1), mentor(2)], total: 2, page: 1, page_size: 100 }))
    .mockResolvedValueOnce(envelope({ mentor_id: 1, is_favorite: false }))
  vi.stubGlobal('fetch', fetch)
  await mount(CompareView)
  await vi.waitFor(() => expect(root.textContent).toContain('导师1'))
  expect(root.textContent).toContain('已选 0 位。请选择 2–3 位导师开始并排对比。')
  root.querySelector<HTMLInputElement>('input[type="checkbox"]')?.click()
  await nextTick()
  expect(root.textContent).toContain('已选 1 位。再选择 1 位即可开始对比。')
  const cancel = [...root.querySelectorAll('li')][0].querySelector('button')
  cancel?.click()
  await vi.waitFor(() => expect(root.textContent).toContain('当前收藏不足 2 位，至少需要 2 位导师才能开始对比。'))
  expect(root.textContent).not.toContain('已选 0 位。')
  root.querySelector<HTMLInputElement>('input[type="checkbox"]')?.click()
  await nextTick()
  expect(root.textContent).toContain('当前收藏不足 2 位，至少需要 2 位导师才能开始对比。')
  expect(root.textContent).not.toContain('再选择 1 位即可开始对比')
})

test('compare hint explains when public favorites are fewer than two', async () => {
  const fetch = vi.fn()
    .mockResolvedValueOnce(envelope({ items: [mentor(9)], total: 1, page: 1, page_size: 100 }))
  vi.stubGlobal('fetch', fetch)
  await mount(CompareView)
  await vi.waitFor(() => expect(root.textContent).toContain('导师9'))
  expect(root.textContent).toContain('当前收藏不足 2 位，至少需要 2 位导师才能开始对比。')
  expect(root.textContent).not.toContain('请选择 2–3 位导师开始并排对比')
  root.querySelector<HTMLInputElement>('input[type="checkbox"]')?.click()
  await nextTick()
  expect(root.textContent).toContain('当前收藏不足 2 位，至少需要 2 位导师才能开始对比。')
  expect(root.textContent).not.toContain('再选择 1 位即可开始对比')
  expect(root.querySelector('.compare-grid')).toBeNull()
})

test('canceling a favorite calls delete and drops it from the list', async () => {
  const fetch = vi.fn()
    .mockResolvedValueOnce(envelope({ items: [mentor(8)], total: 1, page: 1, page_size: 100 }))
    .mockResolvedValueOnce(envelope({ mentor_id: 8, is_favorite: false }))
  vi.stubGlobal('fetch', fetch)
  await mount(CompareView)
  await vi.waitFor(() => expect(root.textContent).toContain('导师8'))
  const cancel = [...root.querySelectorAll('button')].find(button => button.textContent === '取消收藏')
  cancel?.click()
  await vi.waitFor(() => expect(root.textContent).toContain('还没有可对比的公开收藏'))
  expect(String(fetch.mock.calls[1]?.[0])).toContain('/api/me/favorites/8')
  expect(fetch.mock.calls[1]?.[1].method).toBe('DELETE')
})

test('my submissions show a rejection reason and hide the previous account after switching', async () => {
  const fetch = vi.fn()
    .mockResolvedValueOnce(envelope({ items: [owned('甲的导师', 'rejected', '方向写错了')], total: 1, page: 1, page_size: 20 }))
    .mockResolvedValueOnce(envelope({ items: [owned('乙的导师', 'pending', null)], total: 1, page: 1, page_size: 20 }))
  vi.stubGlobal('fetch', fetch)
  await mount(MySubmissionsView)
  await vi.waitFor(() => expect(root.textContent).toContain('方向写错了'))
  app?.unmount()
  signIn('owner-b')
  await mount(MySubmissionsView)
  await vi.waitFor(() => expect(root.textContent).toContain('乙的导师'))
  expect(root.textContent).not.toContain('甲的导师')
})

test('rejected detail refills the form, keeps it after a conflict, and shows pending after success', async () => {
  const record = owned('待补正导师', 'rejected', '请补充论文')
  const fetch = vi.fn()
    .mockResolvedValueOnce(envelope(record))
    .mockResolvedValueOnce(envelope({ items: [{ name: '新学院' }] }))
    .mockResolvedValueOnce(envelope({ status: 'rejected' }, 409, '资料已更新，请重新读取后再提交'))
    .mockResolvedValueOnce(envelope({ id: 4, status: 'pending', updated_at: '2026-12-02T00:00:00Z' }))
  vi.stubGlobal('fetch', fetch)
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/my-submissions/:id', component: MySubmissionDetailView }] })
  await router.push('/my-submissions/4')
  app = createApp(MySubmissionDetailView)
  app.use(router)
  app.mount(root)
  await router.isReady()
  await vi.waitFor(() => expect(root.querySelector<HTMLInputElement>('#name')?.value).toBe('待补正导师'))
  await vi.waitFor(() => expect(root.querySelector<HTMLInputElement>('#manual-college')?.value).toBe(record.college))
  expect(root.textContent).toContain('请补充论文')
  root.querySelector('#name')?.dispatchEvent(new Event('input'))
  const submit = [...root.querySelectorAll('button')].find(button => button.textContent === '按驳回理由重新提交')
  submit?.click()
  await vi.waitFor(() => expect(root.textContent).toContain('资料已更新，请重新读取后再提交'))
  expect(root.querySelector<HTMLInputElement>('#name')?.value).toBe('待补正导师')
  submit?.click()
  await vi.waitFor(() => expect(root.textContent).toContain('当前状态为待审核'))
})
