// 导师知识库接口封装，对齐 docs/spec/api.md 第 1 节（统一信封、路径无尾斜杠）。

export interface MentorPaper {
  title: string
  url: string
}

export interface MentorDto {
  id: number
  name: string
  title: string
  college: string
  major: string
  research_directions: string[]
  topics: string[]
  description: string
  homepage_url: string
  papers: MentorPaper[]
  tags: string[]
  status: string
  created_by: string
  created_at: string
  updated_at: string
}

export interface MentorListResult {
  items: MentorDto[]
  total: number
  page: number
  page_size: number
}

export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

interface Envelope<T> {
  code: number
  message: string
  data: T
}

function apiBase(): string {
  return (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')
}

async function request<T>(path: string): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${apiBase()}${path}`)
  } catch {
    throw new ApiError(0, '无法连接后端服务，请确认后端已启动')
  }
  let envelope: Envelope<T>
  try {
    envelope = (await response.json()) as Envelope<T>
  } catch {
    throw new ApiError(response.status, '后端返回了无法识别的内容')
  }
  if (!response.ok || envelope.code !== 0) {
    throw new ApiError(response.status, envelope.message || `请求失败（${response.status}）`)
  }
  return envelope.data
}

export function fetchMentors(
  options: {
    page?: number
    pageSize?: number
    college?: string
    researchDirection?: string
    tag?: string
  } = {},
): Promise<MentorListResult> {
  const params = new URLSearchParams()
  params.set('page', String(options.page ?? 1))
  params.set('page_size', String(options.pageSize ?? 100))
  if (options.college) params.set('college', options.college)
  if (options.researchDirection) params.set('research_direction', options.researchDirection)
  if (options.tag) params.set('tag', options.tag)
  return request<MentorListResult>(`/api/mentors?${params.toString()}`)
}

export function fetchMentor(id: string | number): Promise<MentorDto> {
  return request<MentorDto>(`/api/mentors/${id}`)
}
