import type { MentorSubmission } from '../api/mentors'

// api.md v1.2 §1.5. Submission vocabulary; browsing options come from API results.
export const researchDirections = [
  '生物系统与计算生物学', '信息、数据、网络与通信科学', '信号处理', '集成电路',
  '程序设计系统', '人工智能', '控制、智能系统与机器人', '操作系统与网络',
  '数据库管理系统', '安全', '理论', '计算机图形学', '人机交互', '计算机体系结构与工程',
]
export function safeWebUrl(value: string | undefined): string | undefined {
  if (!value) return undefined
  try { const url = new URL(value); return ['https:', 'http:'].includes(url.protocol) ? url.href : undefined } catch { return undefined }
}
export function lines(value: string): string[] { return value.split(/\r?\n/).map(x => x.trim()).filter(Boolean) }
const length = (value: string) => [...value].length
export function normalizeResearchDirections(tags: string[]): string[] {
  return [...new Set(tags.map(tag => tag.trim()))]
}

export function validateSubmission(input: MentorSubmission): Record<string, string> {
  const errors: Record<string, string> = {}
  for (const [key, max] of [['name', 100], ['title', 50], ['college', 100], ['major', 100], ['description', 2000]] as const) {
    const value = input[key]?.trim() ?? ''
    if (['name', 'title', 'college'].includes(key) && !value) errors[key] = '请填写此必填字段'
    else if (length(value) > max) errors[key] = `不能超过 ${max} 字`
  }
  if (!input.research_directions.length) errors.research_directions = '请至少选择一个研究方向'
  else if (input.research_directions.some(x => !researchDirections.includes(x))) errors.research_directions = '请选择词表内的研究方向'
  for (const key of ['homepage_url', 'source_url'] as const) {
    if (input[key] && !safeWebUrl(input[key])) errors[key] = '请输入完整的 http:// 或 https:// 链接'
  }
  for (const [key, max] of [['topics', 200], ['tags', 50]] as const) {
    if (input[key]?.some(x => length(x) > max)) errors[key] = `每项不能超过 ${max} 字`
  }
  input.papers?.forEach((paper, index) => {
    if (!paper.title.trim()) errors[`papers.${index}.title`] = '请填写论文标题，或移除此行'
    if (!safeWebUrl(paper.url)) errors[`papers.${index}.url`] = '请输入完整的 http:// 或 https:// 链接'
  })
  return errors
}
