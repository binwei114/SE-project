import { ChatStreamError } from '../api/stream/chatStreamProtocol'
import { computed, ref } from 'vue'
import type { ReplySelectionMode } from '../api/types'
import { normalizeChatInteraction } from '../api/chatInteraction'
import { requestAllChatHistory, type HistoryMessage } from '../api/chatHistory'
import { useAuth } from '../auth/useAuth'
import { requestChatStream, type ChatReference } from '../api/chat'
import { ApiError } from '../api/request'
import { researchDirections } from '../data/mentorSubmission'
import { sessionTitleFromMessages } from '../utils/sessionTitle'
import type { AnswerBasis } from '../api/types'
import {
  readReplyMetadata,
  resolveAnswerBasis,
} from '../api/replyMetadata'

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  status: 'done' | 'loading' | 'error' | 'stopped'
  references: ChatReference[]
  answerBasis?: AnswerBasis
  interestSuggestions?: string[]
  suggestedReplies: string[]
  replySelectionMode: ReplySelectionMode
  retryable?: boolean
  noRelevantInfo: boolean
  stopped: boolean
  error: string
}

const messages = ref<ChatMessage[]>([])
const sessionId = ref('')
const loading = ref(false)

const historyLoading = ref(false)
const historyError = ref('')
const historyRetryable = ref(false)
const historyRevision = ref(0)
const historyTargetId = ref('')

let currentHistoryAbort: AbortController | null = null

let currentAbort: AbortController | null = null
let runId = 0

export function useChatSession() {
  const title = computed(() =>
    sessionTitleFromMessages(messages.value) || '新对话',
  )

  async function send(
    rawText: string,
    options?: { onAccepted?: () => void },
  ): Promise<string | undefined> {
    const text = rawText.trim()
    if (!text || loading.value || historyLoading.value || historyError.value) return

    const ticket = ++runId
    const abort = new AbortController()

    const userMessage = createMessage('user', text)
    const assistantMessage = createMessage('assistant', '')

    assistantMessage.status = 'loading'

    const assistantId = assistantMessage.id

    messages.value.push(userMessage, assistantMessage)

    currentAbort = abort
    loading.value = true

    const isCurrent = () =>
      ticket === runId && !abort.signal.aborted

    try {
      // Notify the caller only after accepting the turn and locking
      // generation, but before starting the first asynchronous request.
      options?.onAccepted?.()

      if (!isCurrent()) return

      const data = await requestChatStream(
        {
          message: text,
          ...(sessionId.value
            ? { session_id: sessionId.value }
            : {}),
        },
        abort.signal,
        {
          onSession(id) {
            if (!isCurrent()) return

            sessionId.value = id
          },
          onDelta(chunk) {
            if (!isCurrent()) return

            updateMessage(assistantId, message => {
              message.content += chunk
            })
          },
        },
      )

      if (!isCurrent()) return

      sessionId.value = data.session_id

      const interaction = normalizeChatInteraction(data)

      updateMessage(assistantId, message => {
        message.status = 'done'
        message.noRelevantInfo = interaction.no_relevant_info
        message.suggestedReplies = interaction.suggested_replies
        message.replySelectionMode = interaction.reply_selection_mode
        message.references = data.references
        message.stopped = false
        message.error = ''

        const metadata = readReplyMetadata(
          data,
          data.references.length,
        )

        message.answerBasis = resolveAnswerBasis(
          metadata,
          data.references.length,
        )

        if (Array.isArray(data.interest_suggestions)) {
          message.interestSuggestions = [...new Set(
            data.interest_suggestions.filter(
              tag => researchDirections.includes(tag),
            ),
          )]
        }
      })
    } catch (error) {
      if (ticket !== runId) return

      if (abort.signal.aborted || isAbortError(error)) {
        updateMessage(assistantId, message => {
          message.status = 'stopped'
          message.stopped = true
          message.references = []
        })

        return assistantId
      }

      if (error instanceof ApiError && error.status === 410) {
        // Retain only the failed current turn.
        // Previous messages belong to the expired session.
        messages.value = messages.value.slice(-2)
      }

      const messageText = handleChatError(error)

      updateMessage(assistantId, message => {
        message.status = 'error'
        message.error = messageText
        message.references = []
        message.retryable =
          !(error instanceof ChatStreamError) || error.retryable

        // Withdrawn references must not remain presented as
        // a valid answer after a visibility failure.
        if (
          error instanceof ChatStreamError &&
          error.streamCode === 'visibility_changed'
        ) {
          message.content = ''
        }
      })
    } finally {
      if (currentAbort === abort) {
        currentAbort = null
      }

      if (ticket === runId) {
        loading.value = false
        historyRevision.value += 1
      }
    }

    return ticket === runId ? assistantId : undefined
  }

  function stop() {
    if (!currentAbort) return

    const abort = currentAbort

    runId += 1
    currentAbort = null

    const assistant = messages.value.at(-1)

    if (
      assistant?.role === 'assistant' &&
      assistant.status === 'loading'
    ) {
      assistant.status = 'stopped'
      assistant.stopped = true
      assistant.references = []
    }

    loading.value = false
    abort.abort()
    historyRevision.value += 1
  }

  function startNew() {
    const abort = currentAbort
    const historyAbort = currentHistoryAbort

    // Invalidate both generation and history reads before aborting.
    runId += 1
    currentAbort = null
    currentHistoryAbort = null

    sessionId.value = ''
    messages.value = []
    loading.value = false

    historyLoading.value = false
    historyError.value = ''
    historyTargetId.value = ''
    historyRetryable.value = false

    abort?.abort()
    historyAbort?.abort()

    if (abort) {
      historyRevision.value += 1
    }
  }

  async function openHistory(targetId: string): Promise<boolean> {
    const auth = useAuth()

    if (
      !targetId ||
      auth.status.value !== 'authenticated'
    ) {
      return false
    }

    const identityRound = auth.authRound.value

    // Clear the old thread and cancel both kinds of requests.
    startNew()

    const ticket = ++runId
    const abort = new AbortController()

    currentHistoryAbort = abort
    historyTargetId.value = targetId
    historyLoading.value = true

    const isCurrent = () =>
      ticket === runId &&
      !abort.signal.aborted &&
      auth.authRound.value === identityRound &&
      auth.status.value === 'authenticated'

    try {
      const rows = await requestAllChatHistory(
        targetId,
        abort.signal,
      )

      if (!isCurrent()) return false

      // Convert the whole history before publishing it.
      const restored = rows.map(restoreMessage)

      messages.value = restored
      sessionId.value = targetId
      historyTargetId.value = ''

      return true
    } catch (error) {
      if (!isCurrent()) return false

      historyError.value = handleHistoryError(error)
      historyRetryable.value = !(
        error instanceof ApiError &&
        (error.status === 403 || error.status === 410)
      )

      if (!historyRetryable.value) {
        historyRevision.value += 1
      }

      return false
    } finally {
      if (currentHistoryAbort === abort) {
        currentHistoryAbort = null

        if (ticket === runId) {
          historyLoading.value = false

          if (
            auth.authRound.value !== identityRound ||
            auth.status.value !== 'authenticated'
          ) {
            historyTargetId.value = ''
            historyError.value = ''
          }
        }
      }
    }
  }

  async function retryHistory(): Promise<boolean> {
    if (
      !historyTargetId.value ||
      historyLoading.value ||
      !historyRetryable.value
    ) {
      return false
    }

    return openHistory(historyTargetId.value)
  }

  async function retry() {
    if (loading.value || historyLoading.value || historyError.value) return

    const assistant = messages.value.at(-1)
    const user = messages.value.at(-2)

    if (
      !assistant ||
      !user ||
      assistant.role !== 'assistant' ||
      assistant.status !== 'error' ||
      assistant.retryable === false ||
      user.role !== 'user'
    ) {
      return
    }

    const text = user.content

    messages.value.splice(messages.value.length - 2, 2)

    return send(text)
  }

  return {
    messages,
    sessionId,
    title,
    loading,
    send,
    stop,
    startNew,
    retry,
    historyLoading,
    historyError,
    historyTargetId,
    historyRetryable,
    historyRevision,
    openHistory,
    retryHistory,
  }
}

function restoreMessage(row: HistoryMessage): ChatMessage {
  const isAssistant = row.role === 'assistant'
  const references = isAssistant ? (row.citations ?? []) : []
  const interaction = normalizeChatInteraction(isAssistant ? row : {})
  const metadata = isAssistant
    ? readReplyMetadata(row, references.length)
    : {}

  return {
    id: `history-${row.id}`,
    role: row.role,
    content: row.content,
    status: 'done',
    references,
    ...(isAssistant
      ? { answerBasis: resolveAnswerBasis(metadata, references.length) }
      : {}),
    suggestedReplies: interaction.suggested_replies,
    replySelectionMode: interaction.reply_selection_mode,
    noRelevantInfo: interaction.no_relevant_info,
    stopped: false,
    error: '',
  }
}

function handleHistoryError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 410) {
      return '该历史会话已过期或不存在，请选择其他会话或新建对话。'
    }

    if (error.status === 403) {
      return '无法访问该历史会话，请选择其他会话。'
    }

    if (error.kind === 'network') {
      return '历史对话加载失败，请检查网络后重试。'
    }

    if (error.kind === 'timeout') {
      return '历史对话加载超时，请重试。'
    }

    if (error.status >= 500) {
      return '历史对话服务暂时不可用，请稍后重试。'
    }
  }

  return '历史对话加载失败，请重试。'
}

function handleChatError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 410) {
      // 会话已经由服务端判定失效。
      // 清除本地会话键，下一次请求将按首次请求重新建会话。
      sessionId.value = ''
      return '当前会话已失效，已切换为新会话，请重新发送本条消息。'
    }

    if (error.status === 429) {
      return '请求过于频繁，请稍后再试。'
    }

    if (error.status === 400 || error.status === 422) {
      return error.message || '输入内容有误，请检查后重新发送。'
    }

    if (error.kind === 'timeout') {
      // 与公共请求层及已确认决策 D06 的措辞一致（frontend_public_api.md）。
      return '请求超时，暂时无法确认结果'
    }

    if (error.kind === 'network') {
      return '网络连接失败，请检查网络或后端服务后重试。'
    }

    if (error.kind === 'protocol') {
      return '对话服务返回格式异常，请稍后重试。'
    }

    if (error.status >= 500) {
      return error.message ||
        '对话服务暂时不可用，请稍后重试。'
    }

    return error.message || '请求失败，请稍后重试。'
  }

  if (error instanceof Error && error.message) {
    return error.message
  }

  return '对话服务暂时不可用，请稍后重试。'
}

function updateMessage(
  id: string,
  patch: (message: ChatMessage) => void,
) {
  const message = messages.value.find((item) => item.id === id)
  if (message) patch(message)
}

function createMessage(
  role: ChatMessage['role'],
  content: string,
): ChatMessage {
  return {
    id: createId(),
    role,
    content,
    status: 'done',
    references: [],
    suggestedReplies: [],
    replySelectionMode: 'single',
    noRelevantInfo: false,
    stopped: false,
    error: '',
  }
}

function createId(): string {
  if (
    typeof crypto !== 'undefined' &&
    typeof crypto.randomUUID === 'function'
  ) {
    return crypto.randomUUID()
  }

  // 这里只生成前端消息 id，不是 session_id。
  return `msg-${Date.now()}-${Math.random().toString(16).slice(2)}`
}

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === 'AbortError'
}