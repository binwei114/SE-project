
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
