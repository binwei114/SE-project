/**
 * Shared session title rules for Issue #131.
 * Length is measured in Unicode code points, not UTF-16 units.
 */

export const SESSION_TITLE_MAX_CHARS = 30

interface TitleMessage {
  role: string
  content: string
}

function normalizeWhitespace(text: string): string {
  return text
    .replace(/[\p{White_Space}\u001c-\u001f]+/gu, ' ')
    .replace(/^ +| +$/g, '')
}

function truncateTitle(text: string): string {
  const chars = Array.from(text)

  if (chars.length <= SESSION_TITLE_MAX_CHARS) {
    return text
  }

  return chars.slice(0, SESSION_TITLE_MAX_CHARS).join('') + '…'
}

/**
 * A valid question must contain at least one Unicode
 * letter or number. CJK characters are included.
 */
export function normalizeSessionTitle(value: unknown): string {
  if (typeof value !== 'string') return ''

  const text = normalizeWhitespace(value)

  if (!/[\p{L}\p{N}]/u.test(text)) {
    return ''
  }

  return truncateTitle(text)
}

/**
 * Use the first valid user message in chronological order.
 * Assistant messages never determine the title.
 */
export function sessionTitleFromMessages(
  messages: readonly TitleMessage[],
): string {
  for (const message of messages) {
    if (message.role !== 'user') continue

    const title = normalizeSessionTitle(message.content)

    if (title) return title
  }

  return ''
}

/**
 * Server titles have already been validated against the
 * complete original question. Do not repeat that validity
 * check against a potentially truncated prefix.
 */
export function normalizeHistoryTitle(value: unknown): string {
  if (typeof value !== 'string') return ''

  return truncateTitle(normalizeWhitespace(value))
}
