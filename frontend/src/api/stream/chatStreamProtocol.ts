import { ApiError } from '../request'
import type { ChatReference, ReplyMetadata } from '../types'
import { normalizeChatInteraction } from '../chatInteraction'
import { readReplyMetadata } from '../replyMetadata'
import type { ChatSseFrame } from './chatSseParser'

export interface ChatStreamDone extends ReplyMetadata {
  session_id: string
  references: ChatReference[]
  no_relevant_info: boolean
  degraded: string[]
  interest_suggestions?: string[]
}

export type ChatStreamEvent =
  | { event: 'meta'; data: { session_id: string } }
  | { event: 'delta'; data: { text: string } }
  | { event: 'done'; data: ChatStreamDone }

export class ChatStreamError extends ApiError {
  constructor(
    public streamCode: string,
    message: string,
    public sessionId: string,
    public retryable: boolean,
  ) {
    super(200, message, 'business')
    this.name = 'ChatStreamError'
  }
}

function protocolError(message: string): never {
  throw new ApiError(200, message, 'protocol')
}

function isStringArray(value: unknown): value is string[] {
  return Array.isArray(value) &&
    value.every(item => typeof item === 'string')
}

function isReference(value: unknown): value is ChatReference {
  if (!value || typeof value !== 'object') return false

  const ref = value as Record<string, unknown>

  return (
    typeof ref.mentor_id === 'number' &&
    Number.isSafeInteger(ref.mentor_id) &&
    ref.mentor_id > 0 &&
    typeof ref.mentor_name === 'string' &&
    typeof ref.field === 'string' &&
    typeof ref.snippet === 'string' &&
    typeof ref.reason === 'string' &&
    ref.url === `/mentors/${ref.mentor_id}`
  )
}

export class ChatStreamProtocol {
  private sessionId = ''
  private terminal = false
  private result?: ChatStreamDone

  constructor(
    private readonly expectedSessionId = '',
  ) {}

  accept(frame: ChatSseFrame): ChatStreamEvent {
    if (this.terminal) {
      protocolError('流式响应结束后仍然收到事件')
    }

    const data = frame.data

    if (frame.event === 'meta') {
      if (this.sessionId) {
        protocolError('重复的 meta 事件')
      }

      if (
        typeof data.session_id !== 'string' ||
        !data.session_id.trim()
      ) {
        protocolError('缺少有效的会话标识')
      }

      if (
        this.expectedSessionId &&
        data.session_id !== this.expectedSessionId
      ) {
        protocolError('返回的会话标识与请求不一致')
      }

      this.sessionId = data.session_id

      return {
        event: 'meta',
        data: { session_id: this.sessionId },
      }
    }

    if (!this.sessionId) {
      protocolError('尚未收到 meta 事件')
    }

    if (frame.event === 'delta') {
      if (typeof data.text !== 'string') {
        protocolError('正文增量格式异常')
      }

      return {
        event: 'delta',
        data: { text: data.text },
      }
    }

    if (data.session_id !== this.sessionId) {
      protocolError('流式事件会话标识不一致')
    }

    if (frame.event === 'error') {
      if (
        typeof data.code !== 'string' ||
        !data.code.trim() ||
        typeof data.message !== 'string' ||
        typeof data.retryable !== 'boolean'
      ) {
        protocolError('流内错误事件格式异常')
      }

      this.terminal = true

      throw new ChatStreamError(
        data.code,
        data.message,
        this.sessionId,
        data.retryable,
      )
    }

    if (
      !Array.isArray(data.references) ||
      !data.references.every(isReference) ||
      typeof data.no_relevant_info !== 'boolean' ||
      !isStringArray(data.degraded)
    ) {
      protocolError('流式完成事件格式异常')
    }

    if (
      data.no_relevant_info &&
      data.references.length > 0
    ) {
      protocolError('无相关信息状态与引用不一致')
    }

    const suggestions = data.interest_suggestions

    if (
      suggestions !== undefined &&
      !isStringArray(suggestions)
    ) {
      protocolError('候选兴趣格式异常')
    }

    this.result = {
      session_id: this.sessionId,
      references: data.references,
      degraded: data.degraded,
      ...readReplyMetadata(
        data,
        data.references.length,
        true,
      ),
      ...normalizeChatInteraction(data),
      ...(suggestions !== undefined
        ? { interest_suggestions: suggestions }
        : {}),
    }

    this.terminal = true

    return {
      event: 'done',
      data: this.result,
    }
  }

  finish(): ChatStreamDone {
    if (!this.result) {
      protocolError('回答生成中断，未收到完成事件，请重试')
    }

    return this.result
  }
}
