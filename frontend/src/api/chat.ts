export interface ChatReference {
  mentor_id: number | string
  mentor_name: string
  field: string
  snippet: string
  url: string
  avatar_url?: string
}

export interface ChatHistoryTurn {
  role: 'user' | 'assistant'
  content: string
}

export interface ChatStreamHandlers {
  onSession?: (sessionId: string) => void
  onDelta: (chunk: string) => void
  onReferences?: (references: ChatReference[], noRelevantInfo: boolean) => void
}

export interface ChatStreamInput {
  message: string
  sessionId: string
  history: ChatHistoryTurn[]
  signal: AbortSignal
  handlers: ChatStreamHandlers
}

interface SsePayload {
  type?: string
  content?: string
  reply?: string
  session_id?: string
  references?: unknown
  no_relevant_info?: boolean
  message?: string
}

interface ChatEnvelope {
  code?: number
  message?: string
  data?: {
    session_id?: string
    reply?: string
    references?: unknown
    no_relevant_info?: boolean
  }
}

export function chatUsesMock(): boolean {
  const flag = import.meta.env.VITE_CHAT_MOCK
  if (flag === 'true') return true
  if (flag === 'false') return false
  return import.meta.env.DEV
}

export async function streamChat(input: ChatStreamInput): Promise<void> {
  if (chatUsesMock()) {
    const { streamMockChat } = await import('./mockChat')
    await streamMockChat(input)
    return
  }
  await streamRemoteChat(input)
}

async function streamRemoteChat(input: ChatStreamInput): Promise<void> {
  const base = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')
  const response = await fetch(`${base}/api/chat`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'text/event-stream, application/json',
    },
    body: JSON.stringify({
      message: input.message,
      session_id: input.sessionId,
      history: input.history,
    }),
    signal: input.signal,
  })

  if (!response.ok) {
    throw new Error(`对话服务返回 ${response.status}`)
  }

  const contentType = response.headers.get('content-type') ?? ''
  if (contentType.includes('text/event-stream') && response.body) {
    await readEventStream(response.body, input)
    return
  }

  const envelope = (await response.json()) as ChatEnvelope
  if (envelope.code !== 0) {
    throw new Error(envelope.message || '请求无效')
  }
  const data = envelope.data
  if (!data) throw new Error('对话服务没有返回内容')
  if (data.session_id) input.handlers.onSession?.(data.session_id)
  const reply =
    data.reply?.trim()
      ? data.reply
      : data.no_relevant_info
        ? '知识库中暂无相关信息。'
        : ''
  await revealText(reply, input.handlers.onDelta, input.signal)
  input.handlers.onReferences?.(readReferences(data.references), Boolean(data.no_relevant_info))
}

export async function revealText(
  text: string,
  onDelta: (chunk: string) => void,
  signal: AbortSignal,
): Promise<void> {
  const size = 2
  for (let index = 0; index < text.length; index += size) {
    throwIfAborted(signal)
    onDelta(text.slice(index, index + size))
    if (index + size < text.length) await wait(24, signal)
  }
}

export function consumeSseBuffer(
  buffer: string,
  emit: (event: string, data: string) => void,
): string {
  const parts = buffer.split(/\r?\n\r?\n/)
  const rest = parts.pop() ?? ''
  for (const part of parts) {
    let event = 'message'
    const dataLines: string[] = []
    for (const line of part.split(/\r?\n/)) {
      if (!line || line.startsWith(':')) continue
      if (line.startsWith('event:')) event = line.slice(6).trim()
      else if (line.startsWith('data:')) dataLines.push(line.slice(5).replace(/^ /, ''))
    }
    if (dataLines.length > 0) emit(event, dataLines.join('\n'))
  }
  return rest
}

async function readEventStream(body: ReadableStream<Uint8Array>, input: ChatStreamInput): Promise<void> {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  const emit = (event: string, data: string) => applySseEvent(event, data, input)

  try {
    while (true) {
      throwIfAborted(input.signal)
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      buffer = consumeSseBuffer(buffer, emit)
    }
    buffer += decoder.decode()
    if (buffer.trim()) consumeSseBuffer(`${buffer}\n\n`, emit)
  } finally {
    reader.releaseLock()
  }
}

function applySseEvent(event: string, data: string, input: ChatStreamInput): void {
  if (data === '[DONE]') return
  let payload: SsePayload
  try {
    payload = JSON.parse(data) as SsePayload
  } catch {
    throw new Error('对话服务返回了无法识别的内容')
  }
  const kind = payload.type || event
  if (kind === 'error') throw new Error(payload.message || '对话生成失败')
  if ((kind === 'session' || payload.session_id) && payload.session_id) {
    input.handlers.onSession?.(payload.session_id)
  }
  if (kind === 'delta' || kind === 'token') {
    if (payload.content) input.handlers.onDelta(payload.content)
    return
  }
  if (kind === 'references') {
    input.handlers.onReferences?.(readReferences(payload.references), Boolean(payload.no_relevant_info))
    return
  }
  if (payload.reply) {
    input.handlers.onDelta(payload.reply)
    return
  }
  if (payload.content && kind !== 'session') input.handlers.onDelta(payload.content)
}

function readReferences(value: unknown): ChatReference[] {
  if (!Array.isArray(value)) return []
  return value.filter(isReference)
}

function isReference(value: unknown): value is ChatReference {
  if (!value || typeof value !== 'object') return false
  const item = value as Record<string, unknown>
  return (
    (typeof item.mentor_id === 'number' || typeof item.mentor_id === 'string') &&
    typeof item.mentor_name === 'string' &&
    typeof item.field === 'string' &&
    typeof item.snippet === 'string' &&
    typeof item.url === 'string'
  )
}

function wait(ms: number, signal: AbortSignal): Promise<void> {
  throwIfAborted(signal)
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => {
      signal.removeEventListener('abort', onAbort)
      resolve()
    }, ms)
    const onAbort = () => {
      clearTimeout(timer)
      reject(new DOMException('The operation was aborted.', 'AbortError'))
    }
    signal.addEventListener('abort', onAbort, { once: true })
  })
}

function throwIfAborted(signal: AbortSignal): void {
  if (signal.aborted) throw new DOMException('The operation was aborted.', 'AbortError')
}
