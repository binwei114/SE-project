// Requires the running frontend proxy, integrated backend, and a real PostgreSQL database.
import { expect, test } from 'vitest'
import { fetchMentor, fetchMentors, submitMentor } from '../../src/api/mentors'
import { requestChat } from '../../src/api/chat'
import { request } from '../../src/api/request'

test('the frontend proxy retrieves the same mentor list and detail from the real backend', async () => {
  const page = await fetchMentors({ pageSize: 2 })
  expect(page.items).toHaveLength(2)
  expect(page.total).toBeGreaterThanOrEqual(13)
  const detail = await fetchMentor(page.items[0].id)
  expect(detail.name).toBe(page.items[0].name)
  expect(detail.status).toBe('approved')
})

test('a real submission can be reviewed, published, cited in chat, and withdrawn', async () => {
  const name = `虚构前端联调-${Date.now()}`
  const submitted = await submitMentor({ name, title: '教授', college: '信息科学技术学院', research_directions: ['人工智能'], description: name, source_url: 'https://example.com/source' })
  expect(submitted.status).toBe('pending')
  const id = submitted.id
  try {
    await expect(fetchMentor(id)).rejects.toMatchObject({ status: 404 })
    const review = await request<{ item: { name: string }; review_records: { decision: string }[] }>(`/api/review/${id}`)
    expect(review.item.name).toBe(name)
    expect(review.review_records.map(r => r.decision)).toEqual(['submit'])
    await request(`/api/review/${id}/approve`, { method: 'POST' })
    expect((await fetchMentor(id)).name).toBe(name)
    const first = await requestChat({ message: name })
    expect(first.session_id).toBeTruthy()
    expect(first.references.some(ref => ref.mentor_id === id)).toBe(true)
    expect(first.references.every(ref => ref.reason && ref.url === `/mentors/${ref.mentor_id}`)).toBe(true)
    const next = await requestChat({ message: name, session_id: first.session_id })
    expect(next.session_id).toBe(first.session_id)
    await request(`/api/review/${id}/withdraw`, { method: 'POST', body: JSON.stringify({ reason: '真实联调结束' }) })
    await expect(fetchMentor(id)).rejects.toMatchObject({ status: 404 })
    const after = await requestChat({ message: name })
    expect(after.references.some(ref => ref.mentor_id === id)).toBe(false)
  } finally {
    const detail = await request<{ item: { status: string } }>(`/api/review/${id}`)
    if (detail.item.status === 'pending') await request(`/api/review/${id}/reject`, { method: 'POST', body: JSON.stringify({ reason: '测试清理' }) })
    if (detail.item.status === 'approved') await request(`/api/review/${id}/withdraw`, { method: 'POST', body: JSON.stringify({ reason: '测试清理' }) })
  }
})
