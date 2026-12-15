import { isSampleMode } from './mode'
import { normalizeChatInteraction } from './chatInteraction'
import { readReplyMetadata } from './replyMetadata'
import type { ReplyMetadata } from './types'
import { protectedStreamRequest } from '../auth/protectedRequest'
import {
  ChatStreamProtocol,
  type ChatStreamDone,
} from './stream/chatStreamProtocol'


import { CHAT_TIMEOUT_MS } from './request'
import { protectedRequest } from '../auth/protectedRequest'
import type {
  ChatRequest,
  ChatResponse,
  ChatReference,
} from './types'

export type {
  ChatRequest,
  ChatResponse,
  ChatReference,
} from './types'

export interface ChatHistoryTurn {
  role: 'user' | 'assistant'
  content: string
}

export interface ChatStreamHandlers {
  onInteraction?: (
    interaction: ReturnType<typeof normalizeChatInteraction>,
  ) => void
  onSession?: (sessionId: string) => void
  onDelta: (chunk: string) => void
  onReplyMetadata?: (metadata: ReplyMetadata) => void
  onReferences?: (
    references: ChatReference[],
    noRelevantInfo: boolean,
  ) => void
}

export interface ChatStreamInput {
  message: string
  sessionId: string
  history: ChatHistoryTurn[]
  signal: AbortSignal
  handlers: ChatStreamHandlers
}

/**
 * 发送需要登录的 AI 对话请求。
 *
 * protectedRequest 会：
 * - 检查当前是否已确认登录
 * - 使用同源 Cookie
 * - 处理当前账号的 HTTP 401
 * - 隔离旧账号迟到的请求结果
 */
export function requestChat(
  input: ChatRequest,
  signal?: AbortSignal,
): Promise<ChatResponse> {
  return protectedRequest<ChatResponse>('/api/chat', {
    method: 'POST',
    body: JSON.stringify(input),
    signal,
    timeoutMs: CHAT_TIMEOUT_MS,
  }).then(data => ({
    ...data,
    ...readReplyMetadata(
      data,
      data.references.length,
      true,
    ),
    ...normalizeChatInteraction(data),
  }))
}

/**
 * Compatibility adapter for existing tests/callers.
 *
 * Despite the historical function name, this does not use or parse SSE.
 * It sends one JSON request and delivers the complete response once.
 */
export async function streamChat(
  input: ChatStreamInput,
): Promise<void> {
  const data = await requestChat(
    {
      message: input.message,
      ...(input.sessionId
        ? { session_id: input.sessionId }
        : {}),
    },
    input.signal,
  )

  input.handlers.onSession?.(data.session_id)
  input.handlers.onDelta(data.reply)
  input.handlers.onReferences?.(
    data.references,
    data.no_relevant_info,
  )

  input.handlers.onReplyMetadata?.(
    readReplyMetadata(data, data.references.length),
  )

  input.handlers.onInteraction?.(
    normalizeChatInteraction(data),
  )
}


export interface ChatIncrementalHandlers {
  onSession: (sessionId: string) => void
  onDelta: (text: string) => void
}

/**
 * P4-04 incremental chat.
 * Real mode consumes the P4-03 SSE endpoint.
 * Explicit sample mode retains the existing JSON sample.
 */
export async function requestChatStream(
  input: ChatRequest,
  signal: AbortSignal,
  handlers: ChatIncrementalHandlers,
): Promise<ChatStreamDone> {
  function ensureActive() {
    if (signal.aborted) {
      throw new DOMException('请求已取消', 'AbortError')
    }
  }

  ensureActive()

  if (isSampleMode()) {
    const data = await requestChat(input, signal)

    ensureActive()
    handlers.onSession(data.session_id)

    ensureActive()
    handlers.onDelta(data.reply)

    ensureActive()

    return {
      session_id: data.session_id,
      references: data.references,
      degraded: [],
      ...readReplyMetadata(data, data.references.length),
      interest_suggestions: data.interest_suggestions,
      ...normalizeChatInteraction(data),
    }
  }

  const protocol = new ChatStreamProtocol(
    input.session_id ?? '',
  )

  await protectedStreamRequest(
    '/api/chat/stream',
    {
      method: 'POST',
      body: JSON.stringify(input),
      signal,
      timeoutMs: CHAT_TIMEOUT_MS,
    },
    frame => {
      ensureActive()

      const event = protocol.accept(frame)

      if (event.event === 'meta') {
        handlers.onSession(event.data.session_id)
      }

      if (event.event === 'delta') {
        handlers.onDelta(event.data.text)
      }
    },
  )

  ensureActive()

  return protocol.finish()
}
