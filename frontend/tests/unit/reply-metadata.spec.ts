import { describe, expect, it } from 'vitest'
import {
  isAnswerBasis,
  normalizeSuggestedReplies,
  readReplyMetadata,
  resolveAnswerBasis,
} from '../../src/api/replyMetadata'

describe('issue 132 reply metadata', () => {
  it.each([
    'knowledge_base',
    'general',
    'mixed',
    'clarification',
  ])('accepts answer basis %s', basis => {
    expect(isAnswerBasis(basis)).toBe(true)
  })

  it.each([
    undefined,
    null,
    '',
    'mentor_search',
    'unknown',
    123,
  ])('rejects unknown answer basis %s', basis => {
    expect(isAnswerBasis(basis)).toBe(false)
  })

  it('rejects a malformed suggestion group without inventing options', () => {
    expect(normalizeSuggestedReplies([
      '  如何联系导师  ',
      '',
      null,
      123,
      '如何联系导师',
      '继续了解研究方向',
      '   ',
    ])).toEqual([])
  })

  it('trims and deduplicates fully valid suggestions', () => {
    expect(normalizeSuggestedReplies([
      '  如何联系导师  ',
      '如何联系导师',
      '继续了解研究方向',
    ])).toEqual(['如何联系导师', '继续了解研究方向'])
  })

  it.each([
    undefined,
    null,
    '如何联系导师',
    {},
    123,
  ])('normalizes non-array suggestions to empty', value => {
    expect(normalizeSuggestedReplies(value)).toEqual([])
  })

  it('accepts a single valid suggestion', () => {
    expect(normalizeSuggestedReplies(['继续'])).toEqual([
      '继续',
    ])
  })

  it('does not reject five valid suggestions', () => {
    const suggestions = ['一', '二', '三', '四', '五']

    expect(normalizeSuggestedReplies(suggestions))
      .toEqual(suggestions)
  })

  it('preserves missing optional fields in legacy responses', () => {
    expect(readReplyMetadata({}, 0, true)).toEqual({})
  })

  it.each([
    ['general', false],
    ['general', true],
    ['clarification', false],
    ['clarification', true],
  ])(
    'accepts %s with no_relevant_info=%s',
    (basis, noRelevantInfo) => {
      expect(readReplyMetadata({
        answer_basis: basis,
        no_relevant_info: noRelevantInfo,
      }, 0, true)).toEqual({
        answer_basis: basis,
      })
    },
  )

  it.each(['knowledge_base', 'mixed'])(
    'accepts %s with references',
    basis => {
      expect(readReplyMetadata({
        answer_basis: basis,
        no_relevant_info: false,
      }, 1, true)).toEqual({
        answer_basis: basis,
      })
    },
  )

  it.each(['general', 'clarification'])(
    'rejects %s with knowledge base references',
    basis => {
      expect(() => readReplyMetadata({
        answer_basis: basis,
      }, 1, true)).toThrow()
    },
  )

  it.each(['knowledge_base', 'mixed'])(
    'rejects %s without references',
    basis => {
      expect(() => readReplyMetadata({
        answer_basis: basis,
      }, 0, true)).toThrow()
    },
  )

  it('rejects references contradicting the retrieval flag', () => {
    expect(() => readReplyMetadata({
      answer_basis: 'knowledge_base',
      no_relevant_info: true,
    }, 1, true)).toThrow()
  })

  it('rejects an explicit invalid basis in live responses', () => {
    expect(() => readReplyMetadata({
      answer_basis: 'invalid',
    }, 0, true)).toThrow()
  })

  it('tolerates invalid optional history metadata', () => {
    expect(readReplyMetadata({
      answer_basis: 'invalid',
      suggested_replies: ['继续', '继续'],
    }, 0)).toEqual({
      suggested_replies: ['继续'],
    })
  })

  it('normalizes malformed optional suggestions', () => {
    expect(readReplyMetadata({
      answer_basis: 'general',
      suggested_replies: 'invalid',
    }, 0, true)).toEqual({
      answer_basis: 'general',
      suggested_replies: [],
    })
  })

  it('uses references to identify legacy knowledge base answers', () => {
    expect(resolveAnswerBasis({}, 1)).toBe(
      'knowledge_base',
    )
  })

  it('does not infer general or no-result from empty references', () => {
    expect(resolveAnswerBasis({}, 0)).toBeUndefined()
  })
})
