import { protectedRequest } from '../auth/protectedRequest'
import type { ChatReference, ReplyMetadata } from './types'
import { normalizeChatInteraction } from './chatInteraction'

/**
 * P4-11: server-side conversation history.
 *
 * History is read-only. Loading messages does not renew
 * the session lifetime or create a new conversation.
 */

export const HISTORY_PAGE_SIZE = 100

export interface HistoryMessage extends ReplyMetadata {
  id: number
  role: 'user' | 'assistant'
  content: string
  citations: ChatReference[] | null
  no_relevant_info?: boolean
  created_at: string
}

export interface ChatHistoryDetail {
  session_id: string
  created_at: string
  last_active_at: string
  expires_at: string
  items: HistoryMessage[]
  total: number
  page: number
  page_size: number
}

/**
 * Read one page of messages from an existing session.
 * Identity checks and HTTP 401 handling remain centralized
 * in protectedRequest.
 */
export function requestChatHistoryPage(
  sessionId: string,
  page = 1,
  pageSize = HISTORY_PAGE_SIZE,
  signal?: AbortSignal,
): Promise<ChatHistoryDetail> {
  const query = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  })

  return protectedRequest<ChatHistoryDetail>(
    `/api/chat/sessions/${encodeURIComponent(sessionId)}?${query}`,
    {
      method: 'GET',
      signal,
    },
  )
}

/**
 * Load all messages present when the history read begins.
 * Never publish a partially loaded conversation.
 */
export async function requestAllChatHistory(
  sessionId: string,
  signal: AbortSignal,
): Promise<HistoryMessage[]> {
  const messages: HistoryMessage[] = []
  let page = 1
  let expectedTotal: number | undefined

  function ensureActive() {
    if (signal.aborted) {
      throw new DOMException('历史读取已取消', 'AbortError')
    }
  }

  while (true) {
    ensureActive()

    const result = await requestChatHistoryPage(
      sessionId,
      page,
      HISTORY_PAGE_SIZE,
      signal,
    )

    ensureActive()

    if (
      !result ||
      result.session_id !== sessionId ||
      result.page !== page ||
      result.page_size !== HISTORY_PAGE_SIZE ||
      !Number.isSafeInteger(result.total) ||
      result.total < 0 ||
      !Array.isArray(result.items) ||
      result.items.length > HISTORY_PAGE_SIZE
    ) {
      throw new Error('历史对话返回格式异常，请重试。')
    }

    expectedTotal ??= result.total

    for (const item of result.items) {
      const previous = messages.at(-1)

      if (
        !item ||
        !Number.isSafeInteger(item.id) ||
        item.id <= 0 ||
        (previous && item.id <= previous.id) ||
        (item.role !== 'user' && item.role !== 'assistant') ||
        typeof item.content !== 'string' ||
        (item.citations !== null &&
          !Array.isArray(item.citations))
      ) {
        throw new Error('历史消息格式或顺序异常，请重试。')
      }

      messages.push({
        ...item,
        ...normalizeChatInteraction(
          item.role === 'assistant' ? item : {},
        ),
      })
    }

    if (messages.length >= expectedTotal) {
      return messages.slice(0, expectedTotal)
    }

    if (result.items.length < HISTORY_PAGE_SIZE) {
      throw new Error('历史消息读取不完整，请重试。')
    }

    page += 1
  }
}

export const HISTORY_LIST_PAGE_SIZE = 20

export interface ChatSessionSummary {
  session_id: string
  created_at: string
  last_active_at: string
  expires_at: string
  message_count: number
  title?: string
  last_message: string
}

export interface ChatSessionList {
  items: ChatSessionSummary[]
  total: number
  page: number
  page_size: number
}

/**
 * List the authenticated user's active sessions.
 * Ordering and expiration filtering are owned by the server.
 */
export async function requestChatSessions(
  page = 1,
  pageSize = HISTORY_LIST_PAGE_SIZE,
  signal?: AbortSignal,
): Promise<ChatSessionList> {
  const query = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  })

  const data = await protectedRequest<ChatSessionList>(
    `/api/chat/sessions?${query}`,
    {
      method: 'GET',
      signal,
    },
  )

  if (signal?.aborted) {
    throw new DOMException('历史列表读取已取消', 'AbortError')
  }

  if (
    !data ||
    !Array.isArray(data.items) ||
    !Number.isSafeInteger(data.total) ||
    data.total < 0 ||
    data.page !== page ||
    data.page_size !== pageSize ||
    data.items.length > pageSize
  ) {
    throw new Error('历史列表返回格式异常')
  }

  for (const item of data.items) {
    if (
      !item ||
      typeof item.session_id !== 'string' ||
      !item.session_id ||
      typeof item.created_at !== 'string' ||
      typeof item.last_active_at !== 'string' ||
      typeof item.expires_at !== 'string' ||
      !Number.isSafeInteger(item.message_count) ||
      item.message_count < 0 ||
      typeof item.last_message !== 'string'
    ) {
      throw new Error('历史会话摘要格式异常')
    }
  }

  return {
    ...data,
    items: data.items.map(item => ({
      ...item,
      title: typeof item.title === 'string' ? item.title : '',
    })),
  }
}
