import { ApiError } from './request'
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
  if (!Array.isArray(value)) return []

  return [...new Set(
    value
      .filter(
        (item): item is string => typeof item === 'string',
      )
      .map(item => item.trim())
      .filter(Boolean),
  )]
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

  return {
    ...(consistent ? { answer_basis: basis } : {}),
    ...(data.suggested_replies !== undefined
      ? {
          suggested_replies: normalizeSuggestedReplies(
            data.suggested_replies,
          ),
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
