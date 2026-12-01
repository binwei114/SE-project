import { normalizeCampusEmail } from '../auth/email'
import { normalizeResearchDirections, researchDirections } from '../data/mentorSubmission'
import records from './sampleMentors.json'
import type { AuthIdentity, ChatRequest, MentorDto } from './types'

const mentors: MentorDto[] = records.map(item => ({ ...item, status: 'approved' }))
let nextSubmissionId = Math.max(...mentors.map(item => item.id)) + 1
const SAMPLE_CODE = '246810'
const sampleCodes = new Map<string, { code: string; acceptedAt: number }>()
const sampleUsers = new Map<string, string>()
const sampleInterests = new Map<string, string[]>()
// 仅供离线样例演示使用，不是真实登录凭证
let sampleIdentity: AuthIdentity | null = null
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

  if (url.pathname === '/api/me/interests') {
    const userId = sampleIdentity?.user.id
    if (!userId) return response({}, 401, '登录已失效，请重新登录')
    return sampleInterestRequest(userId, init)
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

    // 构建本次登录身份
    const loggedInIdentity: AuthIdentity = {
      user: {
        id,
        email,
        display_name: `北大用户${suffix}`,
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
