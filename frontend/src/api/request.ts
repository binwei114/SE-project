export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message)
    this.name = 'ApiError'
  }
}

export interface Envelope<T> { code: number; message: string; data: T }

// Shared by mentor queries and submissions; preserve the server's Chinese message.
export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const base = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')
  let response: Response
  try { response = await fetch(`${base}${path}`, init) } catch (error) {
    if (init.signal?.aborted) throw error
    throw new ApiError(0, '网络连接失败，请检查连接后重试')
  }
  let envelope: Envelope<T>
  try { envelope = await response.json() } catch {
    throw new ApiError(response.status, '服务返回了无法识别的内容，请稍后重试')
  }
  if (!envelope || typeof envelope.code !== 'number' || typeof envelope.message !== 'string' || !('data' in envelope)) {
    throw new ApiError(response.status, '服务返回格式不符合接口约定')
  }
  if (!response.ok || envelope.code !== 0) {
    throw new ApiError(envelope.code || response.status, envelope.message || `请求失败（${response.status}）`)
  }
  return envelope.data
}
