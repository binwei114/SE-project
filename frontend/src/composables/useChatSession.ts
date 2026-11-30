import { computed, ref } from 'vue'
import { requestChat, type ChatReference } from '../api/chat'
import { ApiError } from '../api/request'
import { researchDirections } from '../data/mentorSubmission'

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  status: 'done' | 'loading' | 'error'
  references: ChatReference[]
  interestSuggestions?: string[]
  noRelevantInfo: boolean
  stopped: boolean
  error: string
}

const messages = ref<ChatMessage[]>([])
const sessionId = ref('')
const loading = ref(false)

let currentAbort: AbortController | null = null
let runId = 0

export function useChatSession() {
  const title = computed(() => {
    const firstUserMessage = messages.value.find((item) => item.role === 'user')
    if (!firstUserMessage) return '新对话'

    const text = firstUserMessage.content.replace(/\s+/g, ' ').trim()
    return text.length > 22 ? `${text.slice(0, 22)}…` : text
  })

  async function send(rawText: string) {
    const text = rawText.trim()
    if (!text || loading.value) return

    const ticket = ++runId

    const userMessage = createMessage('user', text)
    const assistantMessage = createMessage('assistant', '')
    assistantMessage.status = 'loading'

    messages.value.push(userMessage, assistantMessage)
    loading.value = true

    const assistantId = assistantMessage.id
    const abort = new AbortController()
    currentAbort = abort

    try {
      const data = await requestChat(
        {
          message: text,
          ...(sessionId.value ? { session_id: sessionId.value } : {}),
        },
        abort.signal,
      )

      if (ticket !== runId) return

      if (!data.session_id) {
        throw new Error('对话服务没有返回会话标识。')
      }

      // session_id 只能采用后端返回值，前端不得自行生成。
      sessionId.value = data.session_id

      updateMessage(assistantId, (message) => {
        message.status = 'done'
        message.noRelevantInfo = data.no_relevant_info
        message.references = data.references
        if (Array.isArray(data.interest_suggestions)) {
          message.interestSuggestions = [...new Set(
            data.interest_suggestions.filter(tag => researchDirections.includes(tag)),
          )]
        }

        // 无相关知识时由页面统一展示固定提示，
        // 不直接使用后端生成文本代替该状态。
        message.content = data.no_relevant_info ? '' : data.reply
      })
    } catch (error) {
      if (ticket !== runId) return

      if (isAbortError(error)) {
        updateMessage(assistantId, (message) => {
          message.status = 'done'
          message.stopped = true
        })
        return
      }

      const messageText = handleChatError(error)

      updateMessage(assistantId, (message) => {
        message.status = 'error'
        message.error = messageText
      })
    } finally {
      if (currentAbort === abort) currentAbort = null
      if (ticket === runId) loading.value = false
    }
  }

  function stop() {
    currentAbort?.abort()
  }

  function startNew() {
    currentAbort?.abort()
    currentAbort = null
    runId += 1

    sessionId.value = ''
    messages.value = []
    loading.value = false
  }

  async function retry() {
    const assistant = messages.value.at(-1)
    const user = messages.value.at(-2)

    if (
      !assistant ||
      !user ||
      assistant.status !== 'error' ||
      user.role !== 'user'
    ) {
      return
    }

    const text = user.content
    messages.value.splice(messages.value.length - 2, 2)
    await send(text)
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
  }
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
      return '对话服务暂时不可用，请稍后重试。'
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