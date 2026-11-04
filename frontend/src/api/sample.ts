import records from './sampleMentors.json'
import type { ChatRequest, MentorDto } from './types'

const mentors: MentorDto[] = records.map(item => ({ ...item, status: 'approved' }))
let nextSubmissionId = Math.max(...mentors.map(item => item.id)) + 1
function response(data: unknown, status = 200, message = 'ok') {
  return new Response(JSON.stringify({ code: status < 400 ? 0 : status, message, data }), { status, headers: { 'Content-Type': 'application/json' } })
}

export async function sampleRequest(path: string, init: RequestInit): Promise<Response> {
  init.signal?.throwIfAborted()
  const url = new URL(path, 'http://sample.local')
  if (url.pathname === '/api/mentors' && (init.method ?? 'GET') === 'GET') {
    const page = Number(url.searchParams.get('page') ?? 1)
    const size = Number(url.searchParams.get('page_size') ?? 20)
    if (!Number.isInteger(page) || page < 1 || !Number.isInteger(size) || size < 1 || size > 100) return response({}, 400, '分页参数超出范围')
    const college = url.searchParams.get('college') ?? ''
    const directions = url.searchParams.getAll('research_direction')
    const tags = url.searchParams.getAll('tag')
    const items = mentors.filter(item => item.college.includes(college) && (!directions.length || directions.some(value => item.research_directions.includes(value))) && (!tags.length || tags.some(value => item.tags.includes(value))))
    return response({ items: items.slice((page - 1) * size, page * size), total: items.length, page, page_size: size })
  }
  if (url.pathname === '/api/mentors' && init.method === 'POST') {
    return response({ id: nextSubmissionId++, status: 'pending', message: '样例模式：仅展示待审回执，资料不入库' }, 201)
  }
  if (url.pathname.startsWith('/api/mentors/')) {
    const item = mentors.find(item => String(item.id) === url.pathname.slice('/api/mentors/'.length))
    return item ? response(item) : response({}, 404, '导师条目不存在')
  }
  if (url.pathname === '/api/chat' && init.method === 'POST') {
    const input: ChatRequest = JSON.parse(String(init.body))
    const query = input.message.trim()
    if (!query || query.length > 2000) return response({}, 400, 'message 不能为空且不得超过 2000 字')
    const matches = mentors.filter(item => query.includes(item.name) || [...item.research_directions, ...item.tags].some(value => query.includes(value) || value.includes(query))).slice(0, 3)
    return response({
      session_id: input.session_id || crypto.randomUUID(),
      reply: matches.length ? `根据虚构样例资料：${matches.map(item => `${item.name}的研究方向为${item.research_directions.join('、')}`).join('；')}` : '知识库中暂无相关信息',
      references: matches.map(item => ({ mentor_id: item.id, mentor_name: item.name, field: 'research_directions', snippet: item.research_directions.join('、').slice(0, 200), url: `/mentors/${item.id}`, reason: '输入匹配该虚构条目的姓名、研究方向或标签' })),
      no_relevant_info: matches.length === 0,
    })
  }
  return response({}, 404, '样例接口不存在')
}
