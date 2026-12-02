const LIBRARY_KEYS = ['page', 'college', 'research_direction', 'tag'] as const
const BASE = 'http://return.invalid'

function forbidden(value: string): boolean {
  return /[\u0000-\u001F\u007F\\]/.test(value)
}

function parseInternal(raw: string): URL | null {
  const value = raw.trim()
  if (!value.startsWith('/') || value.startsWith('//') || value.startsWith('/\\') || forbidden(value)) return null
  if (/^[a-zA-Z][a-zA-Z+\-.]*:/.test(value)) return null
  let decoded = value
  try {
    decoded = decodeURI(value)
  } catch {
    return null
  }
  if (decoded !== value && (forbidden(decoded) || decoded.startsWith('//'))) return null
  let url: URL
  try {
    url = new URL(value, BASE)
  } catch {
    return null
  }
  if (url.origin !== BASE || url.username || url.password) return null
  if (!url.pathname.startsWith('/') || url.pathname.startsWith('//') || forbidden(url.pathname)) return null
  return url
}

function libraryTarget(url: URL): string {
  const params = new URLSearchParams()
  for (const key of LIBRARY_KEYS) {
    for (const item of url.searchParams.getAll(key)) {
      if (forbidden(item) || item.length > 80) continue
      if (key === 'page') {
        if (/^[1-9]\d*$/.test(item)) params.append(key, item)
      } else if (item.trim()) {
        params.append(key, item)
      }
    }
  }
  const query = params.toString()
  return query ? `/mentors?${query}` : '/mentors'
}

function mentorListTarget(raw: string | null): string {
  if (raw == null || raw === '') return ''
  const url = parseInternal(raw)
  if (!url || url.pathname !== '/mentors') return ''
  return libraryTarget(url)
}

/** Shared return target. P3-F2 should call this instead of adding another parser. */
export function resolveReturnTo(raw: unknown): string {
  const value = Array.isArray(raw) ? raw[0] : raw
  if (typeof value !== 'string') return '/'
  const url = parseInternal(value)
  if (!url) return '/'
  const path = url.pathname
  if (path === '/' ) return '/'
  if (path === '/login' || path.startsWith('/login/')) return '/'
  if (path === '/submit') return '/submit'
  if (path === '/admin/review') return '/admin/review'
  if (path === '/interests') return '/interests'
  if (path === '/compare') return '/compare'
  if (path === '/my-submissions') return '/my-submissions'
  const submission = path.match(/^\/my-submissions\/([1-9]\d*)$/)
  if (submission) return `/my-submissions/${submission[1]}`
  if (path === '/mentors') return libraryTarget(url)
  const mentor = path.match(/^\/mentors\/([1-9]\d*)$/)
  if (!mentor) return '/'
  const back = mentorListTarget(url.searchParams.get('returnTo'))
  return back ? `/mentors/${mentor[1]}?returnTo=${encodeURIComponent(back)}` : `/mentors/${mentor[1]}`
}
