import { CHAT_TIMEOUT_MS, request } from './request'
import type { ChatRequest, ChatResponse, ChatReference } from './types'

export type { ChatRequest, ChatResponse, ChatReference } from './types'

export interface ChatHistoryTurn {
  role: 'user' | 'assistant'
  content: string
}

export interface ChatStreamHandlers {
  onSession?: (sessionId: string) => void
  onDelta: (chunk: string) => void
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

export function requestChat(
  input: ChatRequest,
  signal?: AbortSignal,
): Promise<ChatResponse> {
  return request('/api/chat', {
    method: 'POST',
    body: JSON.stringify(input),
    signal,
    timeoutMs: CHAT_TIMEOUT_MS,
  })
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
}