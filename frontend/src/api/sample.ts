import {
  GUIDANCE_WELCOME_OPTIONS,
  GUIDANCE_EXPLORATION_OPTIONS,
} from './chatInteraction'

import { normalizeCampusEmail } from '../auth/email'
import { validateDisplayName } from '../auth/displayName'
import { normalizeResearchDirections, researchDirections } from '../data/mentorSubmission'
import records from './sampleMentors.json'
import type { AuthIdentity, ChatRequest, MentorDto, MentorSubmission, OwnSubmission } from './types'
import { validateSubmission } from '../data/mentorSubmission'

const mentors: MentorDto[] = records.map(item => ({ ...item, status: 'approved' }))
let nextSubmissionId = Math.max(...mentors.map(item => item.id)) + 1
const SAMPLE_CODE = '246810'
const sampleCodes = new Map<string, { code: string; acceptedAt: number }>()
const sampleUsers = new Map<string, string>()
const sampleDisplayNames = new Map<string, string>()
const sampleInterests = new Map<string, string[]>()
const sampleFavorites = new Map<string, Set<number>>()
const sampleOwned = new Map<string, OwnSubmission[]>()
// 仅供离线样例演示使用，不是真实登录凭证
let sampleIdentity: AuthIdentity | null = null
function ownedRecord(id: number, userId: string, input: MentorSubmission, status: OwnSubmission['status'], reason: string | null, updatedAt: string): OwnSubmission {
  return {
    id,
    name: input.name,
    title: input.title,
    college: input.college,
    major: input.major ?? '',
    research_directions: input.research_directions ?? [],
    topics: input.topics ?? [],
    description: input.description ?? '',
    homepage_url: input.homepage_url ?? null,
    papers: input.papers ?? [],
    tags: input.tags ?? [],
    source_url: input.source_url ?? null,
    status,
    created_by: userId,
    created_at: updatedAt,
    updated_at: updatedAt,
    embedding_status: 'not_applicable',
    latest_rejection_reason: reason,
  }
}

function pageParams(url: URL) {
  const page = Number(url.searchParams.get('page') ?? 1)
  const size = Number(url.searchParams.get('page_size') ?? 20)
  if (!Number.isInteger(page) || page < 1 || !Number.isInteger(size) || size < 1 || size > 100) return null
  return { page, size }
}

function samplePersonalRequest(url: URL, init: RequestInit): Response | null {
  const userId = sampleIdentity?.user.id
  const favoriteId = url.pathname.match(/^\/api\/me\/favorites\/([1-9]\d*)$/)
  const submissionId = url.pathname.match(/^\/api\/me\/submissions\/([1-9]\d*)$/)
  const resubmitId = url.pathname.match(/^\/api\/me\/submissions\/([1-9]\d*)\/resubmit$/)
  const isPersonal = url.pathname === '/api/me/favorites' || favoriteId || url.pathname === '/api/me/submissions' || submissionId || resubmitId
  if (!isPersonal) return null
  if (!userId) return response({}, 401, '登录已失效，请重新登录')
  if (url.pathname === '/api/me/favorites' && (init.method ?? 'GET') === 'GET') {
    const paging = pageParams(url)
    if (!paging) return response({}, 400, '分页参数超出范围')
    const ids = [...(sampleFavorites.get(userId) ?? [])].filter(id => mentors.some(item => item.id === id && item.status === 'approved')).sort((a, b) => a - b)
    const items = ids.map(id => mentors.find(item => item.id === id)).filter((item): item is MentorDto => Boolean(item))
    return response({ items: items.slice((paging.page - 1) * paging.size, paging.page * paging.size), total: items.length, page: paging.page, page_size: paging.size })
  }
  if (favoriteId && (init.method ?? 'GET') === 'GET') {
    const id = Number(favoriteId[1])
    const mentor = mentors.find(item => item.id === id && item.status === 'approved')
    if (!mentor) return response({}, 404, '导师条目不存在或未公开')
    return response({ mentor_id: id, is_favorite: sampleFavorites.get(userId)?.has(id) ?? false })
  }
  if (favoriteId && init.method === 'PUT') {
    const id = Number(favoriteId[1])
    const mentor = mentors.find(item => item.id === id && item.status === 'approved')
    if (!mentor) return response({}, 404, '导师条目不存在或未公开')
    const saved = sampleFavorites.get(userId) ?? new Set<number>()
    saved.add(id)
    sampleFavorites.set(userId, saved)
    return response({ mentor_id: id, is_favorite: true })
  }
  if (favoriteId && init.method === 'DELETE') {
    const id = Number(favoriteId[1])
    sampleFavorites.get(userId)?.delete(id)
    return response({ mentor_id: id, is_favorite: false })
  }
  if (url.pathname === '/api/me/submissions' && (init.method ?? 'GET') === 'GET') {
    const paging = pageParams(url)
    if (!paging) return response({}, 400, '分页参数超出范围')
    const items = [...(sampleOwned.get(userId) ?? [])].sort((a, b) => b.id - a.id)
    return response({ items: items.slice((paging.page - 1) * paging.size, paging.page * paging.size), total: items.length, page: paging.page, page_size: paging.size })
  }
  if (submissionId && !resubmitId && (init.method ?? 'GET') === 'GET') {
    const item = sampleOwned.get(userId)?.find(entry => entry.id === Number(submissionId[1]))
    return item ? response(item) : response({}, 404, '提交不存在')
  }
  if (resubmitId && init.method === 'POST') {
    const list = sampleOwned.get(userId) ?? []
    const item = list.find(entry => entry.id === Number(resubmitId[1]))
    if (!item) return response({}, 404, '提交不存在')
    let body: MentorSubmission & { expected_updated_at?: unknown }
    try { body = JSON.parse(String(init.body)) } catch { return response({}, 422, '请求体不是合法 JSON') }
    if (typeof body.expected_updated_at !== 'string') return response({}, 422, '缺少 expected_updated_at')
    if (item.status !== 'rejected' || body.expected_updated_at !== item.updated_at) return response({ status: item.status }, 409, '资料已更新，请重新读取后再提交')
    const { expected_updated_at: _ignored, ...input } = body
    const errors = validateSubmission(input)
    const message = Object.values(errors)[0]
    if (message) return response({}, 400, message)
    const updated = ownedRecord(item.id, userId, input, 'pending', item.latest_rejection_reason, new Date().toISOString())
    updated.created_at = item.created_at
    list.splice(list.indexOf(item), 1, updated)
    return response({ id: updated.id, status: 'pending', updated_at: updated.updated_at })
  }
  return null
}

function response(data: unknown, status = 200, message = 'ok') {
  return new Response(JSON.stringify({ code: status < 400 ? 0 : status, message, data }), { status, headers: { 'Content-Type': 'application/json' } })
}

function interestEtag(userId: string, tags: string[]) {
  return '"' + encodeURIComponent(JSON.stringify([userId, tags])) + '"'
}

function sampleInterestRequest(userId: string, init: RequestInit): Response {
  const current = sampleInterests.get(userId) ?? []
  let tags = current
  if (init.method === 'PUT') {
    let input: unknown
    try {
      input = JSON.parse(String(init.body))
    } catch (error) {
      if (!(error instanceof SyntaxError)) throw error
      return response({}, 422, '请求体不是合法 JSON')
    }
    if (
      !input || typeof input !== 'object' || Object.keys(input).length !== 1 ||
      !('tags' in input) || !Array.isArray(input.tags) ||
      input.tags.length > researchDirections.length ||
      !input.tags.every(tag => typeof tag === 'string' && Array.from(tag).length <= 50)
    ) return response({}, 422, '请求参数不合法')

    tags = normalizeResearchDirections(input.tags)
    if (tags.some(tag => !researchDirections.includes(tag))) {
      return response({}, 400, 'tags 包含未收录的研究方向')
    }
    const expected = new Headers(init.headers).get('If-Match')
    if (expected !== null && expected !== interestEtag(userId, current)) {
      return response({}, 412, '兴趣已在其他窗口变更，请重新确认')
    }
    sampleInterests.set(userId, tags)
  } else if ((init.method ?? 'GET') !== 'GET') {
    return response({}, 405, '请求方法不允许')
  }
  const result = response({ tags })
  result.headers.set('ETag', interestEtag(userId, tags))
  return result
}

export async function sampleRequest(path: string, init: RequestInit): Promise<Response> {
  init.signal?.throwIfAborted()
  const url = new URL(path, 'http://sample.local')

  // 模拟查询当前登录身份
  if (
    url.pathname === '/api/auth/me' &&
    (init.method ?? 'GET') === 'GET'
  ) {
    if (!sampleIdentity) {
      return response({}, 401, '登录已失效，请重新登录')
    }

    return response(sampleIdentity)
  }

  // 模拟退出登录
  if (
    url.pathname === '/api/auth/logout' &&
    init.method === 'POST'
  ) {
    sampleIdentity = null
    return response({})
  }

  if (url.pathname === '/api/me' && init.method === 'PATCH') {
    if (!sampleIdentity) {
      return response({}, 401, '登录已失效，请重新登录')
    }

    let body: unknown
    try {
      body = JSON.parse(String(init.body))
    } catch {
      return response({}, 422, '请求体不是合法 JSON')
    }
    if (
      !body || typeof body !== 'object' ||
      Object.keys(body).length !== 1 ||
      !('display_name' in body) ||
      typeof (body as { display_name?: unknown }).display_name !== 'string'
    ) {
      return response({}, 422, '请求参数不合法')
    }

    const validation = validateDisplayName(
      (body as { display_name: string }).display_name,
    )
    if (!validation.ok) {
      return response({}, 400, validation.message)
    }

    sampleDisplayNames.set(sampleIdentity.user.email, validation.value)
    sampleIdentity = {
      ...sampleIdentity,
      user: {
        ...sampleIdentity.user,
        display_name: validation.value,
      },
    }
    return response(sampleIdentity.user)
  }

  if (url.pathname === '/api/me/interests') {
    const userId = sampleIdentity?.user.id
    if (!userId) return response({}, 401, '登录已失效，请重新登录')
    return sampleInterestRequest(userId, init)
  }

  const personal = samplePersonalRequest(url, init)
  if (personal) return personal

  if (url.pathname === '/api/mentors/colleges') {
    const names = mentors.filter(m => m.status === 'approved').map(m => m.college.split('（')[0]!.trim())
    return response({ items: [...new Set(names.filter(Boolean))].sort().map(name => ({ name })) })
  }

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
    const id = nextSubmissionId++
    const userId = sampleIdentity?.user.id
    if (userId) {
      let input: MentorSubmission = { name: '样例提交', title: '', college: '', research_directions: [] }
      try { input = JSON.parse(String(init.body)) as MentorSubmission } catch { /* 样例回执仍返回，不把解析失败写成已入库。 */ }
      const now = new Date().toISOString()
      const list = sampleOwned.get(userId) ?? []
      list.unshift(ownedRecord(id, userId, input, 'pending', null, now))
      sampleOwned.set(userId, list)
    }
    return response({ id, status: 'pending', message: '样例模式：仅展示待审回执，资料不入库' }, 201)
  }
  if (url.pathname.startsWith('/api/mentors/')) {
    const item = mentors.find(item => String(item.id) === url.pathname.slice('/api/mentors/'.length))
    return item ? response(item) : response({}, 404, '导师条目不存在')
  }
  if (url.pathname === '/api/chat' && init.method === 'POST') {
    const input: ChatRequest = JSON.parse(String(init.body))
    const query = input.message.trim()
    if (!query || query.length > 2000) return response({}, 400, 'message 不能为空且不得超过 2000 字')

    // Explicit sample mode only: deterministic guidance examples.
    const guidanceReply = (
      reply: string,
      options: readonly string[],
      mode: 'single' | 'multiple' = 'single',
    ) => response({
      session_id: input.session_id || crypto.randomUUID(),
      reply: `样例模式：${reply}`,
      references: [],
      no_relevant_info: false,
      suggested_replies: [...options],
      reply_selection_mode: mode,
    })

    if (query === GUIDANCE_WELCOME_OPTIONS[0]) {
      return guidanceReply(
        '学过的课程或做过的事情里，哪些体验让你更想继续探索？',
        GUIDANCE_EXPLORATION_OPTIONS,
        'multiple',
      )
    }

    if (query === GUIDANCE_WELCOME_OPTIONS[1]) {
      return guidanceReply(
        '你已经对哪些研究方向感兴趣？也可以直接输入具体方向。',
        ['人工智能', '数据科学', '计算机体系结构'],
      )
    }

    if (query === GUIDANCE_WELCOME_OPTIONS[2]) {
      return guidanceReply(
        '你可以输入候选导师的姓名，或者告诉我你最希望了解哪些信息。',
        ['研究方向', '代表论文', '进一步联系前的准备'],
      )
    }

    if (query.startsWith('我选择：')) {
      return guidanceReply(
        '这些体验可以作为探索研究兴趣的起点。你希望先了解研究问题，还是先看看虚构导师样例？',
        ['想先了解具体研究问题', '看看这个方向的导师', '换个方向'],
      )
    }

    if (
      query === '跳过这个问题' ||
      query === '暂时不确定' ||
      query === '换个方向'
    ) {
      return guidanceReply(
        '没关系，我们可以从其他经历出发，也可以先了解一些研究问题的例子。',
        GUIDANCE_EXPLORATION_OPTIONS,
        'multiple',
      )
    }

    if (query === '想先了解具体研究问题') {
      return guidanceReply(
        '例如，可以探索如何让计算机识别图像，或者如何从数据中发现规律。',
        ['人工智能', '数据科学', '换个方向'],
      )
    }

    if (query === '看看这个方向的导师') {
      return guidanceReply(
        '请选择或输入具体研究方向，以便从虚构导师资料中查找对应条目。',
        ['人工智能', '数据科学', '计算机体系结构'],
      )
    }

    if (query === '进一步联系前的准备') {
      return guidanceReply(
        '可以先阅读公开研究介绍，整理个人经历，并准备想向导师了解的问题。',
        ['研究方向', '代表论文'],
      )
    }
    const matches = mentors.filter(item => query.includes(item.name) || [...item.research_directions, ...item.tags].some(value => query.includes(value) || value.includes(query))).slice(0, 3)
    return response({
      session_id: input.session_id || crypto.randomUUID(),
      reply: matches.length ? `根据虚构样例资料：${matches.map(item => `${item.name}的研究方向为${item.research_directions.join('、')}`).join('；')}` : '知识库中暂无相关信息',
      references: matches.map(item => ({ mentor_id: item.id, mentor_name: item.name, field: 'research_directions', snippet: item.research_directions.join('、').slice(0, 200), url: `/mentors/${item.id}`, reason: '输入匹配该虚构条目的姓名、研究方向或标签' })),
      no_relevant_info: matches.length === 0,
    })
  }
  // ================================
  // 1. 发送邮箱验证码
  // ================================
  if (
    url.pathname === '/api/auth/email-code' &&
    init.method === 'POST'
  ) {
    const body = JSON.parse(String(init.body)) as {
      email?: unknown
    }

    const email =
      typeof body.email === 'string'
        ? normalizeCampusEmail(body.email)
        : null

    if (!email) {
      return response({}, 400, '请输入有效的北大邮箱')
    }

    const now = Date.now()
    const previous = sampleCodes.get(email)

    if (
      previous &&
      now - previous.acceptedAt < 60_000
    ) {
      return response(
        {
          retry_after_seconds: Math.ceil(
            (60_000 - (now - previous.acceptedAt)) / 1000,
          ),
        },
        429,
        '请求过于频繁，请稍后重试',
      )
    }

    sampleCodes.set(email, {
      code: SAMPLE_CODE,
      acceptedAt: now,
    })

    return response({
      retry_after_seconds: 60,
    })
  }

  // ================================
  // 2. 使用验证码登录
  // ================================
  if (
    url.pathname === '/api/auth/login' &&
    init.method === 'POST'
  ) {
    const body = JSON.parse(String(init.body)) as {
      email?: unknown
      code?: unknown
    }

    const email =
      typeof body.email === 'string'
        ? normalizeCampusEmail(body.email)
        : null

    const code =
      typeof body.code === 'string'
        ? body.code.trim()
        : ''

    // 检查邮箱
    if (!email) {
      return response({}, 400, '请输入有效的北大邮箱')
    }

    // 检查验证码格式
    if (!/^[0-9]{6}$/.test(code)) {
      return response({}, 400, '验证码须为6位数字')
    }

    // 检查验证码是否正确
    const pending = sampleCodes.get(email)

    if (!pending || pending.code !== code) {
      return response({}, 400, '验证码错误或已失效')
    }

    // 验证码使用后立即失效
    sampleCodes.delete(email)

    // 获取或创建样例用户
    const id =
      sampleUsers.get(email) ?? crypto.randomUUID()

    sampleUsers.set(email, id)

    const suffix =
      email
        .split('@')[0]
        ?.replace(/[^a-z0-9]/g, '')
        .slice(-4) || 'user'

    // 构建本次登录身份；修改过的显示名在样例会话内保留
    const loggedInIdentity: AuthIdentity = {
      user: {
        id,
        email,
        display_name: sampleDisplayNames.get(email) ?? `北大用户${suffix}`,
      },
      expires_at: new Date(
        Date.now() + 86_400_000,
      ).toISOString(),
    }

    // P3-F2 新增：
    // 记住当前样例账号，供 /me 查询
    sampleIdentity = loggedInIdentity

    // 登录成功
    return response(loggedInIdentity)
  }

  // ================================
  // 3. 查询当前登录身份
  // ================================
  if (
    url.pathname === '/api/auth/me' &&
    (init.method ?? 'GET') === 'GET'
  ) {
    // 没有有效的样例登录身份
    if (
      !sampleIdentity ||
      Date.parse(sampleIdentity.expires_at) <= Date.now()
    ) {
      sampleIdentity = null

      return response(
        {},
        401,
        '登录已失效，请重新登录',
      )
    }

    // 返回当前登录用户
    return response(sampleIdentity)
  }

  // ================================
  // 4. 退出当前账号
  // ================================
  if (
    url.pathname === '/api/auth/logout' &&
    init.method === 'POST'
  ) {
    // 清除当前模拟身份
    sampleIdentity = null

    // 模拟服务端确认退出
    return response({})
  }

  // ================================
  // 5. 未找到匹配的模拟 API
  // ================================
  return response({}, 404, '样例接口不存在')
}
