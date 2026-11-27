import type { Envelope } from './types'
import { isSampleMode } from './mode'
export type { Envelope } from './types'

export type ApiErrorKind = 'http' | 'business' | 'network' | 'protocol' | 'timeout'
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public kind: ApiErrorKind = 'http',
    public code?: number,
    public data?: unknown,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}
export interface RequestOptions extends RequestInit {
  timeoutMs?: number
  onHeaders?: (headers: Headers) => void
}
export const REQUEST_TIMEOUT_MS = 30_000
export const CHAT_TIMEOUT_MS = 120_000

// Transport only: no UI, automatic retries, navigation, or session changes.
export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { timeoutMs = REQUEST_TIMEOUT_MS, signal, onHeaders, ...init } = options
  if (signal?.aborted) throw new DOMException('请求已取消', 'AbortError')
  const controller = new AbortController()
  const cancel = () => controller.abort()
  signal?.addEventListener('abort', cancel, { once: true })
  let timedOut = false
  const timer = setTimeout(() => { timedOut = true; controller.abort() }, timeoutMs)
  const headers = new Headers(init.headers)
  if (!headers.has('Accept')) headers.set('Accept', 'application/json')
  if (typeof init.body === 'string' && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json')
  const base = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')
  let response: Response | undefined
  try {
    const requestInit = { ...init, headers, signal: controller.signal }
    response = isSampleMode()
      ? await (await import('./sample')).sampleRequest(path, requestInit)
      : await fetch(`${base}${path}`, requestInit)
    const envelope: unknown = await response.json()
    if (!envelope || typeof envelope !== 'object' ||
        !('code' in envelope) || !Number.isInteger(envelope.code) ||
        !('message' in envelope) || typeof envelope.message !== 'string' || !('data' in envelope)) {
      throw new ApiError(response.status, '服务返回格式不符合接口约定', 'protocol')
    }
    const result = envelope as Envelope<T>
    if (!response.ok || result.code !== 0) {
      throw new ApiError(response.status, result.message || `请求失败（${response.status}）`, response.ok ? 'business' : 'http', result.code, result.data)
    }
    onHeaders?.(response.headers)
    return result.data
  } catch (error) {
    // Caller cancellation is intentional, including replacement by a newer query.
    if (signal?.aborted) throw new DOMException('请求已取消', 'AbortError')
    if (timedOut) throw new ApiError(0, '请求超时，暂时无法确认结果', 'timeout')
    if (error instanceof ApiError) throw error
    if (error instanceof SyntaxError) {
      throw new ApiError(response?.status ?? 0, '服务返回了无法识别的内容，请稍后重试', 'protocol')
    }
    throw new ApiError(response?.status ?? 0, '网络连接失败，请检查连接后重试', 'network')
  } finally {
    clearTimeout(timer)
    signal?.removeEventListener('abort', cancel)
  }
}
