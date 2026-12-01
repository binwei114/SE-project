import { Utf8StreamDecoder } from './utf8Decoder'

export type ChatSseEventName =
  | 'meta'
  | 'delta'
  | 'done'
  | 'error'

export interface ChatSseFrame {
  event: ChatSseEventName
  data: Record<string, unknown>
}

/**
 * Parses the SSE frame format defined by P4-03.
 *
 * A network chunk may contain multiple frames, part of a
 * frame, or part of a UTF-8 character.
 */
export class ChatSseParser {
  private readonly decoder = new Utf8StreamDecoder()
  private buffer = ''
  private finished = false

  push(chunk: Uint8Array): ChatSseFrame[] {
    if (this.finished) {
      throw new Error('SSE parser is already finished')
    }

    this.buffer += this.decoder.push(chunk)

    return this.drain()
  }

  finish(): ChatSseFrame[] {
    if (this.finished) {
      throw new Error('SSE parser is already finished')
    }

    this.finished = true
    this.buffer += this.decoder.finish()

    const frames = this.drain()

    if (this.buffer.length !== 0) {
      throw new Error('Incomplete SSE frame at end of stream')
    }

    return frames
  }

  private drain(): ChatSseFrame[] {
    const frames: ChatSseFrame[] = []

    while (true) {
      const separator = /\r?\n\r?\n/.exec(this.buffer)

      if (!separator) break

      const raw = this.buffer.slice(0, separator.index)

      this.buffer = this.buffer.slice(
        separator.index + separator[0].length,
      )

      if (raw === '') continue

      frames.push(parseFrame(raw))
    }

    return frames
  }
}

function parseFrame(raw: string): ChatSseFrame {
  const lines = raw.split(/\r?\n/)

  if (
    lines.length !== 2 ||
    !lines[0].startsWith('event:') ||
    !lines[1].startsWith('data:')
  ) {
    throw new Error('Invalid SSE frame format')
  }

  const event = lines[0].slice(6).trim()

  if (
    event !== 'meta' &&
    event !== 'delta' &&
    event !== 'done' &&
    event !== 'error'
  ) {
    throw new Error('Unknown SSE event type')
  }

  const data: unknown = JSON.parse(
    lines[1].slice(5).trim(),
  )

  if (
    data === null ||
    typeof data !== 'object' ||
    Array.isArray(data)
  ) {
    throw new Error('Invalid SSE event payload')
  }

  return {
    event,
    data: data as Record<string, unknown>,
  }
}
