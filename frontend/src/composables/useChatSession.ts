import { computed, ref, watch } from 'vue'
import { streamChat, type ChatHistoryTurn, type ChatReference } from '../api/chat'

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  status: 'done' | 'streaming' | 'error'
  references: ChatReference[]
  noRelevantInfo: boolean
  stopped: boolean
  error: string
}

export interface Conversation {
  id: string
  sessionId: string
  title: string
  updatedAt: number
  messages: ChatMessage[]
}

const STORAGE_KEY = 'se-chat.v1'

const stored = readStorage()
const threads = ref<Conversation[]>(stored.threads)
const activeId = ref(stored.activeId || createId())
const activeThread = threads.value.find((item) => item.id === activeId.value)
const sessionId = ref(activeThread?.sessionId || createId())
const messages = ref<ChatMessage[]>(activeThread ? normalizeLoaded(activeThread.messages) : [])
const streaming = ref(false)
let currentAbort: AbortController | null = null
let runId = 0
let hydrating = false
let saveTimer = 0

if (!activeThread) activeId.value = activeId.value || createId()

watch(messages, () => scheduleSave(), { deep: true })
watch(sessionId, () => scheduleSave())

export function useChatSession() {
  const history = computed(() =>
    [...threads.value].filter((item) => item.messages.length > 0).sort((a, b) => b.updatedAt - a.updatedAt),
  )
  const activeTitle = computed(() => history.value.find((item) => item.id === activeId.value)?.title || '新对话')

  async function send(rawText: string) {
    const text = rawText.trim()
    if (!text || streaming.value) return

    const ticket = ++runId
    const userMessage = createMessage('user', text)
    const assistantMessage = createMessage('assistant', '')
    assistantMessage.status = 'streaming'
    messages.value.push(userMessage, assistantMessage)
    streaming.value = true

    const historyTurns: ChatHistoryTurn[] = messages.value
      .filter((item) => item.status === 'done' && item.content.trim() && item.id !== assistantMessage.id)
      .filter((item) => item.id !== userMessage.id)
      .map((item) => ({ role: item.role, content: item.content }))

    const assistantId = assistantMessage.id
    const abort = new AbortController()
    currentAbort = abort

    try {
      await streamChat({
        message: text,
        sessionId: sessionId.value,
        history: historyTurns,
        signal: abort.signal,
        handlers: {
          onSession(nextId) {
            if (ticket === runId) sessionId.value = nextId
          },
          onDelta(chunk) {
            if (ticket !== runId) return
            updateMessage(assistantId, (message) => {
              message.content += chunk
            })
          },
          onReferences(references, noRelevantInfo) {
            if (ticket !== runId) return
            updateMessage(assistantId, (message) => {
              message.references = references
              message.noRelevantInfo = noRelevantInfo
            })
          },
        },
      })
      if (ticket !== runId) return
      updateMessage(assistantId, (message) => {
        message.status = 'done'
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
      const messageText = error instanceof Error && error.message ? error.message : '对话服务暂时不可用，请稍后重试。'
      updateMessage(assistantId, (message) => {
        message.status = 'error'
        message.error = messageText
      })
    } finally {
      if (currentAbort === abort) currentAbort = null
      if (ticket === runId) streaming.value = false
      if (ticket === runId) flushSave()
    }
  }

  function stop() {
    currentAbort?.abort()
  }

  function startNew() {
    settleActive()
    flushSave()
    if (messages.value.length === 0) return
    activeId.value = createId()
    sessionId.value = createId()
    messages.value = []
    flushSave()
  }

  function openThread(id: string) {
    if (id === activeId.value) return
    const found = threads.value.find((item) => item.id === id)
    if (!found) return
    settleActive()
    flushSave()
    hydrating = true
    activeId.value = found.id
    sessionId.value = found.sessionId
    messages.value = cloneMessages(found.messages)
    hydrating = false
    flushSave()
  }

  function removeThread(id: string) {
    if (id === activeId.value) {
      settleActive()
      activeId.value = createId()
      sessionId.value = createId()
      hydrating = true
      messages.value = []
      hydrating = false
    }
    threads.value = threads.value.filter((item) => item.id !== id)
    flushSave()
  }

  async function retry() {
    const assistant = messages.value.at(-1)
    const user = messages.value.at(-2)
    if (!assistant || !user || assistant.status !== 'error' || user.role !== 'user') return
    const text = user.content
    messages.value.splice(messages.value.length - 2, 2)
    await send(text)
  }

  return {
    messages,
    threads: history,
    activeId,
    activeTitle,
    streaming,
    send,
    stop,
    startNew,
    openThread,
    removeThread,
    retry,
  }
}

function settleActive() {
  currentAbort?.abort()
  currentAbort = null
  runId += 1
  streaming.value = false
  for (const message of messages.value) {
    if (message.status === 'streaming') {
      message.status = 'done'
      message.stopped = true
    }
  }
}

function scheduleSave() {
  if (hydrating) return
  window.clearTimeout(saveTimer)
  saveTimer = window.setTimeout(flushSave, 160)
}

function flushSave() {
  window.clearTimeout(saveTimer)
  saveActive()
}

function saveActive() {
  if (hydrating) return
  if (messages.value.length === 0) {
    threads.value = threads.value.filter((item) => item.id !== activeId.value)
    writeStorage()
    return
  }
  const record: Conversation = {
    id: activeId.value,
    sessionId: sessionId.value,
    title: titleFrom(messages.value),
    updatedAt: Date.now(),
    messages: cloneMessages(messages.value),
  }
  const index = threads.value.findIndex((item) => item.id === activeId.value)
  if (index === -1) threads.value.unshift(record)
  else threads.value[index] = record
  writeStorage()
}

function updateMessage(id: string, patch: (message: ChatMessage) => void) {
  const message = messages.value.find((item) => item.id === id)
  if (message) patch(message)
}

function createMessage(role: ChatMessage['role'], content: string): ChatMessage {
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

function titleFrom(list: ChatMessage[]): string {
  const text = list.find((item) => item.role === 'user')?.content.replace(/\s+/g, ' ').trim() || '新对话'
  return text.length > 22 ? `${text.slice(0, 22)}…` : text
}

function cloneMessages(list: ChatMessage[]): ChatMessage[] {
  return JSON.parse(JSON.stringify(list)) as ChatMessage[]
}

function normalizeLoaded(list: ChatMessage[]): ChatMessage[] {
  return cloneMessages(list).map((message) =>
    message.status === 'streaming' ? { ...message, status: 'done', stopped: true } : message,
  )
}

function createId(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') return crypto.randomUUID()
  return `msg-${Date.now()}-${Math.random().toString(16).slice(2)}`
}

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === 'AbortError'
}

function readStorage(): { activeId: string; threads: Conversation[] } {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return { activeId: '', threads: [] }
    const parsed = JSON.parse(raw) as { activeId?: unknown; threads?: unknown }
    const threads = Array.isArray(parsed.threads) ? parsed.threads.filter(isConversation) : []
    return { activeId: typeof parsed.activeId === 'string' ? parsed.activeId : '', threads }
  } catch {
    return { activeId: '', threads: [] }
  }
}

function writeStorage() {
  try {
    localStorage.setItem(
      STORAGE_KEY,
      JSON.stringify({ activeId: activeId.value, threads: threads.value }),
    )
  } catch {
    // 浏览器拒绝写入时，当前页面里的对话仍然可用。
  }
}

function isConversation(value: unknown): value is Conversation {
  if (!value || typeof value !== 'object') return false
  const item = value as Partial<Conversation>
  return typeof item.id === 'string' && typeof item.sessionId === 'string' && typeof item.title === 'string' && Array.isArray(item.messages)
}
