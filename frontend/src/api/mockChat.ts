import type { Mentor } from '../../mentors/data'
import { collegeName, mentors as MENTORS } from '../../mentors/data'
import type { ChatReference, ChatStreamInput } from './chat'
import { revealText } from './chat'

const KEYWORDS: Record<string, string[]> = {
  'wen-yu': ['温予', '医学', '影像', '生物医学'],
  'ye-heng': ['叶衡', '信号', '通信'],
  'song-yan': ['宋研', '集成电路', '低功耗', '芯片'],
  'gu-an': ['顾安', '软件工程', '程序分析'],
  'lu-xing': ['陆行', '机器人', '具身', '强化学习'],
  'lin-zhiyuan': ['林知远', '机器学习', '分布式', '模型压缩'],
  'shen-yue': ['沈悦', '计算机视觉', '视觉', '多模态'],
  'zhou-jing': ['周景', '自然语言', '检索', '知识增强', '大模型', 'NLP'],
  'xu-qing': ['许清', '数据库', '存储', '查询'],
  'chen-mo': ['陈墨', '算法', '密码', '理论', '复杂性'],
  'jiang-ning': ['江宁', '人机交互', '可视化', '交互'],
}

const FOLLOW_UP = /他|她|这位|他们|她们|前面|刚才|继续|详细|展开|呢|那个|第一|第二|对比|区别|比较|哪位|招生|进组/

const COMPARE = /区别|对比|比较|相比|和|跟/

export function selectMockMentors(message: string, historyText: string): Mentor[] {
  const current = rankMentors(message)
  if (/有哪些导师|导师有哪些|全部导师|有什么导师/.test(message) && current.length === 0) {
    return MENTORS
  }
  const previous = rankMentors(historyText)
  if (current.length > 0 && COMPARE.test(message)) return mergeMentors(previous, current)
  if (current.length > 0) return current
  if (FOLLOW_UP.test(message)) return previous
  return []
}

export function buildMockReply(
  message: string,
  mentors: Mentor[],
  hasHistory: boolean,
): { reply: string; noRelevantInfo: boolean } {
  if (mentors.length === 0) {
    return {
      reply: '知识库中暂无相关信息。可以换一个科研方向、课题或导师相关的问题，或到导师库按学院和方向浏览。',
      noRelevantInfo: true,
    }
  }
  if (hasHistory && mentors.length === 1) {
    const mentor = mentors[0]
    return {
      reply: `结合前面的问题，${mentor.name}（${mentor.title}）的简介写明：${mentor.intro}`,
      noRelevantInfo: false,
    }
  }
  if (mentors.length === 1) {
    const mentor = mentors[0]
    return {
      reply: [
        `根据知识库，${lineFor(mentor)}`,
        `相关课题包括：${mentor.topics.join('；')}。`,
        '详细简介见下方出处，可进入导师库对应条目。',
      ].join('\n'),
      noRelevantInfo: false,
    }
  }
  const shown = mentors.slice(0, 4)
  const lines = shown.map((mentor) => lineFor(mentor))
  const lead = /区别|对比|比较/.test(message) ? '根据知识库，可以把这几位导师放在一起看：' : '根据知识库，相关导师有：'
  const more = mentors.length > shown.length ? `\n导师库里还有其他条目，可以按学院或方向继续筛选。` : ''
  return {
    reply: [lead, ...lines, '点开下方出处可进入导师详情。这些都是虚构示例。' + more].join('\n'),
    noRelevantInfo: false,
  }
}

function lineFor(mentor: Mentor) {
  return `${mentor.name}（${mentor.title}，${collegeName(mentor.collegeId)}）方向包括${mentor.tags.join('、')}。`
}

export async function streamMockChat(input: ChatStreamInput): Promise<void> {
  const lastUserQuestion = [...input.history].reverse().find((turn) => turn.role === 'user')?.content ?? ''
  const mentors = selectMockMentors(input.message, lastUserQuestion)
  const { reply, noRelevantInfo } = buildMockReply(input.message, mentors, input.history.length > 0)
  input.handlers.onSession?.(input.sessionId)
  await revealText(reply, input.handlers.onDelta, input.signal)
  input.handlers.onReferences?.(
    mentors.map((mentor) => toReference(mentor)),
    noRelevantInfo,
  )
}

function mergeMentors(previous: Mentor[], current: Mentor[]): Mentor[] {
  const merged = [...previous]
  for (const mentor of current) {
    if (!merged.some((item) => item.id === mentor.id)) merged.push(mentor)
  }
  return merged
}

function rankMentors(text: string): Mentor[] {
  return MENTORS
    .map((mentor) => ({ mentor, score: scoreMentor(mentor, text) }))
    .filter((item) => item.score > 0)
    .sort((a, b) => b.score - a.score)
    .map((item) => item.mentor)
}

function scoreMentor(mentor: Mentor, text: string): number {
  return (KEYWORDS[mentor.id] ?? [mentor.name]).reduce(
    (total, keyword) => (text.includes(keyword) ? total + keyword.length : total),
    0,
  )
}

function toReference(mentor: Mentor): ChatReference {
  return {
    mentor_id: mentor.id,
    mentor_name: mentor.name,
    field: 'tags',
    snippet: `${collegeName(mentor.collegeId)} · ${mentor.tags.join('、')}`,
    url: `/mentors/${mentor.id}`,
  }
}
