import type {
  ChatInteractionFields,
  ReplySelectionMode,
} from './types'

export const GUIDANCE_WELCOME_TEXT =
  '你好，我可以陪你一起探索研究兴趣、寻找导师。你现在更接近哪种情况？'

export const GUIDANCE_WELCOME_OPTIONS = [
  '还不知道自己喜欢什么',
  '已有感兴趣的方向，想找导师',
  '已有候选导师，想进一步了解',
] as const

export const GUIDANCE_EXPLORATION_OPTIONS = [
  '编程实现一个功能',
  '理解数学原理',
  '分析数据或实验现象',
] as const

export interface NormalizedChatInteraction
  extends Required<ChatInteractionFields> {
  no_relevant_info: boolean
}

/**
 * Normalize optional interaction fields without invalidating
 * an otherwise usable assistant response.
 */
export function normalizeChatInteraction(
  input: unknown,
): NormalizedChatInteraction {
  const data: Record<string, unknown> =
    input && typeof input === 'object'
      ? input as Record<string, unknown>
      : {}

  const rawMode = data.reply_selection_mode
  const noRelevantInfo = data.no_relevant_info === true

  // Missing mode is compatible with older single-choice replies.
  // An explicitly invalid mode must not create actionable options.
  if (
    rawMode !== undefined &&
    rawMode !== 'single' &&
    rawMode !== 'multiple'
  ) {
    return {
      suggested_replies: [],
      reply_selection_mode: 'single',
      no_relevant_info: noRelevantInfo,
    }
  }

  const mode: ReplySelectionMode =
    rawMode === 'multiple' ? 'multiple' : 'single'

  const rawOptions = data.suggested_replies

  const options = Array.isArray(rawOptions) &&
    rawOptions.every(
      (item): item is string =>
        typeof item === 'string' && item.trim().length > 0,
    )
    ? rawOptions.map(item => item.trim())
    : []

  return {
    suggested_replies: [...new Set(options)],
    reply_selection_mode: mode,
    no_relevant_info: noRelevantInfo,
  }
}

/**
 * Convert confirmed options to an ordinary user message.
 * Multiple choices follow display order, not click order.
 */
export function formatSelectedReply(
  options: readonly string[],
  selected: readonly string[],
  mode: ReplySelectionMode,
): string | undefined {
  if (mode !== 'single' && mode !== 'multiple') {
    return
  }

  const chosen = new Set(selected)

  if (
    chosen.size === 0 ||
    [...chosen].some(item => !options.includes(item))
  ) {
    return
  }

  const ordered = [...new Set(options)]
    .filter(item => chosen.has(item))

  if (mode === 'single') {
    return ordered.length === 1
      ? ordered[0]
      : undefined
  }

  return `我选择：${ordered.join('；')}`
}
