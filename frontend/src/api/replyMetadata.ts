import { ApiError } from './request'
import { normalizeChatInteraction } from './chatInteraction'
import type { AnswerBasis, ReplyMetadata } from './types'

const ANSWER_BASES: readonly AnswerBasis[] = [
  'knowledge_base',
  'general',
  'mixed',
  'clarification',
]

export function isAnswerBasis(
  value: unknown,
): value is AnswerBasis {
  return (
    typeof value === 'string' &&
    ANSWER_BASES.includes(value as AnswerBasis)
  )
}

export function normalizeSuggestedReplies(
  value: unknown,
): string[] {
  return normalizeChatInteraction({
    suggested_replies: value,
  }).suggested_replies
}

/**
 * Parse optional reply metadata without inferring retrieval status.
 *
 * Live responses validate explicit answer bases.
 * History tolerates missing or invalid optional metadata,
 * preserving the original message and citations.
 */
export function readReplyMetadata(
  input: unknown,
  referenceCount: number,
  strict = false,
): ReplyMetadata {
  const data = (
    input && typeof input === 'object' ? input : {}
  ) as Record<string, unknown>

  const basis = isAnswerBasis(data.answer_basis)
    ? data.answer_basis
    : undefined

  const usesKnowledgeBase =
    basis === 'knowledge_base' || basis === 'mixed'

  const consistent =
    basis !== undefined &&
    usesKnowledgeBase === (referenceCount > 0) &&
    !(data.no_relevant_info === true && referenceCount > 0)

  if (
    strict &&
    (
      (data.no_relevant_info === true && referenceCount > 0) ||
      (data.answer_basis !== undefined && !consistent)
    )
  ) {
    throw new ApiError(
      200,
      '回复依据与引用格式不一致',
      'protocol',
    )
  }

  const interaction = normalizeChatInteraction(data)

  return {
    ...(consistent ? { answer_basis: basis } : {}),
    ...(data.suggested_replies !== undefined ||
        data.reply_selection_mode !== undefined
      ? {
          suggested_replies:
            interaction.suggested_replies,
          ...(data.reply_selection_mode !== undefined
            ? {
                reply_selection_mode:
                  interaction.reply_selection_mode,
              }
            : {}),
        }
      : {}),
  }
}

export function resolveAnswerBasis(
  metadata: ReplyMetadata,
  referenceCount: number,
): AnswerBasis | undefined {
  return metadata.answer_basis ??
    (referenceCount > 0 ? 'knowledge_base' : undefined)
}
