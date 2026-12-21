import { describe, expect, it } from 'vitest'
import {
  ChatStreamProtocol,
  ChatStreamError,
} from '../../src/api/stream/chatStreamProtocol'

const reference = {
  mentor_id: 12,
  mentor_name: 'Example mentor',
  field: 'research_directions',
  snippet: 'GIS',
  url: '/mentors/12',
  reason: 'Relevant research',
}

const done = {
  session_id: 'session-a',
  references: [reference],
  no_relevant_info: false,
  degraded: [],
}

const streamError = {
  session_id: 'session-a',
  code: 'generation_failed',
  message: 'Generation interrupted',
  retryable: true,
}

function initialized() {
  const protocol = new ChatStreamProtocol()

  protocol.accept({
    event: 'meta',
    data: { session_id: 'session-a' },
  })

  return protocol
}

describe('chat stream protocol', () => {
  it('accepts meta, multiple deltas and done', () => {
    const protocol = new ChatStreamProtocol()

    expect(protocol.accept({
      event: 'meta',
      data: { session_id: 'session-a' },
    })).toEqual({
      event: 'meta',
      data: { session_id: 'session-a' },
    })

    const first = protocol.accept({
      event: 'delta',
      data: { text: '地理' },
    })

    const second = protocol.accept({
      event: 'delta',
      data: { text: '信息科学' },
    })

    expect(first).toEqual({
      event: 'delta',
      data: { text: '地理' },
    })

    expect(second).toEqual({
      event: 'delta',
      data: { text: '信息科学' },
    })

    protocol.accept({ event: 'done', data: done })

    expect(protocol.finish()).toEqual({
      ...done,
      suggested_replies: [],
      reply_selection_mode: 'single',
    })
  })

  it('preserves the existing session ID', () => {
    const protocol = new ChatStreamProtocol('session-a')

    expect(protocol.accept({
      event: 'meta',
      data: { session_id: 'session-a' },
    }).data).toEqual({
      session_id: 'session-a',
    })
  })

  it('rejects a different session ID', () => {
    const protocol = new ChatStreamProtocol('session-a')

    expect(() => protocol.accept({
      event: 'meta',
      data: { session_id: 'session-b' },
    })).toThrow()
  })

  it('rejects an empty session ID', () => {
    const protocol = new ChatStreamProtocol()

    expect(() => protocol.accept({
      event: 'meta',
      data: { session_id: ' ' },
    })).toThrow()
  })

  it('rejects delta before meta', () => {
    const protocol = new ChatStreamProtocol()

    expect(() => protocol.accept({
      event: 'delta',
      data: { text: 'GIS' },
    })).toThrow()
  })

  it('rejects duplicate meta', () => {
    const protocol = initialized()

    expect(() => protocol.accept({
      event: 'meta',
      data: { session_id: 'session-a' },
    })).toThrow()
  })

  it('rejects invalid delta payloads', () => {
    const protocol = initialized()

    expect(() => protocol.accept({
      event: 'delta',
      data: { text: 123 },
    })).toThrow()
  })

  it('rejects done from another session', () => {
    const protocol = initialized()

    expect(() => protocol.accept({
      event: 'done',
      data: {
        ...done,
        session_id: 'session-b',
      },
    })).toThrow()
  })

  it('rejects malformed final references', () => {
    const protocol = initialized()

    expect(() => protocol.accept({
      event: 'done',
      data: {
        ...done,
        references: [{ mentor_id: 'invalid' }],
      },
    })).toThrow()
  })

  it('rejects unsafe reference URLs', () => {
    const protocol = initialized()

    expect(() => protocol.accept({
      event: 'done',
      data: {
        ...done,
        references: [{
          ...reference,
          url: 'javascript:alert(1)',
        }],
      },
    })).toThrow()
  })

  it('accepts no relevant information', () => {
    const protocol = initialized()

    protocol.accept({
      event: 'done',
      data: {
        ...done,
        references: [],
        no_relevant_info: true,
      },
    })

    expect(protocol.finish().no_relevant_info).toBe(true)
    expect(protocol.finish().references).toEqual([])
  })

  it('rejects contradictory no-information responses', () => {
    const protocol = initialized()

    expect(() => protocol.accept({
      event: 'done',
      data: {
        ...done,
        no_relevant_info: true,
      },
    })).toThrow()
  })

  it('preserves optional interest suggestions', () => {
    const protocol = initialized()

    protocol.accept({
      event: 'done',
      data: {
        ...done,
        interest_suggestions: ['GIS'],
      },
    })

    expect(protocol.finish().interest_suggestions)
      .toEqual(['GIS'])
  })

  it('rejects malformed interest suggestions', () => {
    const protocol = initialized()

    expect(() => protocol.accept({
      event: 'done',
      data: {
        ...done,
        interest_suggestions: [123],
      },
    })).toThrow()
  })

  it('preserves server stream error information', () => {
    const protocol = initialized()

    try {
      protocol.accept({
        event: 'error',
        data: streamError,
      })

      expect.unreachable('Expected a stream error')
    } catch (error) {
      expect(error).toBeInstanceOf(ChatStreamError)

      expect(error).toMatchObject({
        streamCode: 'generation_failed',
        sessionId: 'session-a',
        retryable: true,
        kind: 'business',
      })
    }
  })

  it('rejects error events from another session', () => {
    const protocol = initialized()

    expect(() => protocol.accept({
      event: 'error',
      data: {
        ...streamError,
        session_id: 'session-b',
      },
    })).toThrow()
  })

  it('rejects EOF without done', () => {
    const protocol = initialized()

    protocol.accept({
      event: 'delta',
      data: { text: 'Partial answer' },
    })

    expect(() => protocol.finish()).toThrow()
  })

  it('rejects events after done', () => {
    const protocol = initialized()

    protocol.accept({
      event: 'done',
      data: done,
    })

    expect(() => protocol.accept({
      event: 'delta',
      data: { text: 'Late answer' },
    })).toThrow()
  })

  it('does not turn a failed stream into success', () => {
    const protocol = initialized()

    expect(() => protocol.accept({
      event: 'error',
      data: streamError,
    })).toThrow(ChatStreamError)

    expect(() => protocol.finish()).toThrow()
  })
})

describe('issue 132 reply strategy stream protocol', () => {
  it.each([
    ['general', false],
    ['general', true],
    ['clarification', false],
    ['clarification', true],
  ])(
    'preserves %s with no_relevant_info=%s',
    (basis, noRelevantInfo) => {
      const protocol = initialized()

      protocol.accept({
        event: 'done',
        data: {
          ...done,
          references: [],
          answer_basis: basis,
          no_relevant_info: noRelevantInfo,
          suggested_replies: [
            '继续了解',
            '换个方向',
          ],
        },
      })

      expect(protocol.finish()).toMatchObject({
        references: [],
        answer_basis: basis,
        no_relevant_info: noRelevantInfo,
        suggested_replies: [
          '继续了解',
          '换个方向',
        ],
      })
    },
  )

  it('preserves a mixed response and its citations', () => {
    const protocol = initialized()

    protocol.accept({
      event: 'done',
      data: {
        ...done,
        answer_basis: 'mixed',
        suggested_replies: [],
      },
    })

    expect(protocol.finish()).toMatchObject({
      answer_basis: 'mixed',
      references: [reference],
      no_relevant_info: false,
      suggested_replies: [],
    })
  })

  it('accepts legacy replies with empty references', () => {
    const protocol = initialized()

    protocol.accept({
      event: 'done',
      data: {
        ...done,
        references: [],
        no_relevant_info: false,
      },
    })

    expect(protocol.finish().answer_basis).toBeUndefined()
    expect(protocol.finish().no_relevant_info).toBe(false)
  })

  it('disables the entire malformed suggestion group', () => {
    const protocol = initialized()

    protocol.accept({
      event: 'done',
      data: {
        ...done,
        references: [],
        answer_basis: 'general',
        suggested_replies: [
          '继续',
          ' 继续 ',
          '',
          123,
        ],
      },
    })

    expect(protocol.finish().suggested_replies)
      .toEqual([])
  })

  it('rejects an explicit contradictory answer basis', () => {
    const protocol = initialized()

    expect(() => protocol.accept({
      event: 'done',
      data: {
        ...done,
        answer_basis: 'general',
      },
    })).toThrow()
  })
})
