import { describe, expect, it } from 'vitest'
import { ChatSseParser } from '../../src/api/stream/chatSseParser'

const encoder = new TextEncoder()

function encode(text: string): Uint8Array {
  return encoder.encode(text)
}

function frame(event: string, data: unknown): string {
  return `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`
}

describe('P4-03 SSE frame parser', () => {
  it('parses one complete meta frame', () => {
    const parser = new ChatSseParser()

    expect(
      parser.push(encode(
        frame('meta', { session_id: 'session-a' }),
      )),
    ).toEqual([
      {
        event: 'meta',
        data: { session_id: 'session-a' },
      },
    ])

    expect(parser.finish()).toEqual([])
  })

  it('parses multiple frames in one network chunk', () => {
    const parser = new ChatSseParser()

    const input =
      frame('meta', { session_id: 'a' }) +
      frame('delta', { text: 'hello' }) +
      frame('done', {
        session_id: 'a',
        references: [],
        no_relevant_info: false,
        degraded: [],
      })

    expect(
      parser.push(encode(input)).map(item => item.event),
    ).toEqual(['meta', 'delta', 'done'])

    expect(parser.finish()).toEqual([])
  })

  it('buffers incomplete frames without emitting events', () => {
    const parser = new ChatSseParser()

    expect(parser.push(encode('event: delta\n'))).toEqual([])
    expect(parser.push(encode('data: {"text":"GIS"}\n'))).toEqual([])

    expect(parser.push(encode('\n'))).toEqual([
      {
        event: 'delta',
        data: { text: 'GIS' },
      },
    ])
  })

  it('handles Chinese UTF-8 split one byte at a time', () => {
    const parser = new ChatSseParser()
    const text = '地理信息科学 GIS \u{1F30D}'
    const bytes = encode(frame('delta', { text }))

    const events = []

    for (const byte of bytes) {
      events.push(...parser.push(Uint8Array.of(byte)))
    }

    events.push(...parser.finish())

    expect(events).toEqual([
      {
        event: 'delta',
        data: { text },
      },
    ])
  })

  it('preserves escaped newlines in Markdown content', () => {
    const parser = new ChatSseParser()

    const text = '# Title\n\n- Item 1\n- Item 2'

    expect(
      parser.push(encode(frame('delta', { text }))),
    ).toEqual([
      {
        event: 'delta',
        data: { text },
      },
    ])
  })

  it('accepts CRLF frame separators across chunks', () => {
    const parser = new ChatSseParser()

    expect(parser.push(encode(
      'event: delta\r\ndata: {"text":"GIS"}\r\n\r',
    ))).toEqual([])

    expect(parser.push(encode('\n'))).toEqual([
      {
        event: 'delta',
        data: { text: 'GIS' },
      },
    ])
  })

  it('parses a stream-level error frame', () => {
    const parser = new ChatSseParser()

    const data = {
      code: 'generation_failed',
      message: 'Generation failed',
      session_id: 'a',
      retryable: true,
    }

    expect(
      parser.push(encode(frame('error', data))),
    ).toEqual([{ event: 'error', data }])
  })

  it('rejects an incomplete final frame', () => {
    const parser = new ChatSseParser()

    parser.push(encode(
      'event: delta\ndata: {"text":"GIS"}',
    ))

    expect(() => parser.finish()).toThrow()
  })

  it('rejects malformed JSON', () => {
    const parser = new ChatSseParser()

    expect(() => {
      parser.push(encode(
        'event: delta\ndata: {invalid}\n\n',
      ))
    }).toThrow()
  })

  it('rejects an unknown event name', () => {
    const parser = new ChatSseParser()

    expect(() => {
      parser.push(encode(frame('unknown', {})))
    }).toThrow()
  })

  it('rejects non-object event payloads', () => {
    for (const value of [null, [], 'text', 123]) {
      const parser = new ChatSseParser()

      expect(() => {
        parser.push(encode(frame('delta', value)))
      }).toThrow()
    }
  })

  it('rejects invalid UTF-8', () => {
    const parser = new ChatSseParser()

    expect(() => {
      parser.push(Uint8Array.of(255))
    }).toThrow()
  })

  it('rejects chunks received after completion', () => {
    const parser = new ChatSseParser()

    parser.finish()

    expect(() => {
      parser.push(encode(frame('delta', { text: 'late' })))
    }).toThrow()
  })
})
