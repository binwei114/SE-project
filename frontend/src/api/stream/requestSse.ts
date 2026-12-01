import {
  ApiError,
  CHAT_TIMEOUT_MS,
  type RequestOptions,
} from '../request'
import {
  ChatSseParser,
  type ChatSseFrame,
} from './chatSseParser'

export async function requestSse(
  path: string,
  options: RequestOptions,
  onFrame: (frame: ChatSseFrame) => void,
): Promise<void> {
  const {
    timeoutMs = CHAT_TIMEOUT_MS,
    signal,
    onHeaders,
    ...init
  } = options

  if (signal?.aborted) {
    throw new DOMException('请求已取消', 'AbortError')
  }

  const controller = new AbortController()
  let timedOut = false
  let response: Response | undefined
  let reader: ReadableStreamDefaultReader<Uint8Array> | undefined

  const cancel = () => controller.abort()

  const cancelReader = () => {
    if (reader) {
      void reader.cancel().catch(() => {})
    }
  }

  signal?.addEventListener('abort', cancel, { once: true })

  controller.signal.addEventListener(
    'abort',
    cancelReader,
    { once: true },
  )

  const timer = setTimeout(() => {
    timedOut = true
    controller.abort()
  }, timeoutMs)

  const headers = new Headers(init.headers)
  headers.set('Accept', 'text/event-stream')

  if (
    typeof init.body === 'string' &&
    !headers.has('Content-Type')
  ) {
    headers.set('Content-Type', 'application/json')
  }

  const base = (
    import.meta.env.VITE_API_BASE_URL ?? ''
  ).replace(/\/$/, '')

  const parser = new ChatSseParser()

  function checkCancellation() {
    if (controller.signal.aborted) {
      throw new DOMException('请求已取消', 'AbortError')
    }
  }

  function deliver(frames: ChatSseFrame[]) {
    for (const frame of frames) {
      checkCancellation()
      onFrame(frame)
      checkCancellation()
    }
  }

  function parse(chunk?: Uint8Array): ChatSseFrame[] {
    try {
      return chunk === undefined
        ? parser.finish()
        : parser.push(chunk)
    } catch {
      throw new ApiError(
        response?.status ?? 0,
        '流式响应格式异常',
        'protocol',
      )
    }
  }

  try {
    response = await fetch(`${base}${path}`, {
      ...init,
      headers,
      signal: controller.signal,
    })

    checkCancellation()

    if (!response.ok) {
      let envelope: unknown

      try {
        envelope = await response.json()
      } catch {
        checkCancellation()

        throw new ApiError(
          response.status,
          `请求失败（${response.status}）`,
          'http',
        )
      }

      checkCancellation()

      if (
        envelope &&
        typeof envelope === 'object' &&
        'code' in envelope &&
        typeof envelope.code === 'number' &&
        'message' in envelope &&
        typeof envelope.message === 'string'
      ) {
        throw new ApiError(
          response.status,
          envelope.message || `请求失败（${response.status}）`,
          'http',
          envelope.code,
          'data' in envelope ? envelope.data : undefined,
        )
      }

      throw new ApiError(
        response.status,
        `请求失败（${response.status}）`,
        'http',
      )
    }

    const contentType = (
      response.headers.get('Content-Type') ?? ''
    ).split(';')[0].trim().toLowerCase()

    if (contentType !== 'text/event-stream' || !response.body) {
      throw new ApiError(
        response.status,
        '服务未返回有效的 SSE 响应',
        'protocol',
      )
    }

    reader = response.body.getReader()

    onHeaders?.(response.headers)

    while (true) {
      checkCancellation()

      const { done, value } = await reader.read()

      checkCancellation()

      if (done) break

      if (value) {
        const frames = parse(value)
        deliver(frames)

        // A valid done frame confirms server-side persistence.
        // Do not wait for the HTTP connection to close.
        if (frames.some(frame => frame.event === 'done')) {
          deliver(parse())
          return
        }
      }
    }

    deliver(parse())
    checkCancellation()
  } catch (error) {
    if (signal?.aborted) {
      throw new DOMException('请求已取消', 'AbortError')
    }

    if (timedOut) {
      throw new ApiError(
        0,
        '请求超时，暂时无法确认结果',
        'timeout',
      )
    }

    if (error instanceof ApiError) throw error

    if (
      error instanceof DOMException &&
      error.name === 'AbortError'
    ) {
      throw error
    }

    throw new ApiError(
      response?.status ?? 0,
      '网络连接失败或流式响应中断',
      'network',
    )
  } finally {
    clearTimeout(timer)

    signal?.removeEventListener('abort', cancel)

    controller.signal.removeEventListener(
      'abort',
      cancelReader,
    )

    if (reader) {
      void reader.cancel().catch(() => {})
      reader.releaseLock()
    } else if (response?.body && !response.body.locked) {
      void response.body.cancel().catch(() => {})
    }
  }
}
