import {
  afterEach,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from 'vitest'

import { effectScope, ref, type EffectScope } from 'vue'

vi.mock('../../src/auth/useAuth', () => ({
  useAuth: () => auth,
}))

vi.mock('../../src/composables/useChatSession', () => ({
  useChatSession: () => ({ historyRevision }),
}))

vi.mock('../../src/api/mode', () => ({
  isSampleMode: () => false,
}))

vi.mock('../../src/api/chatHistory', () => ({
  HISTORY_LIST_PAGE_SIZE: 20,
  requestChatSessions: vi.fn(),
}))

import {
  requestChatSessions,
  type ChatSessionList,
  type ChatSessionSummary,
} from '../../src/api/chatHistory'

import { useChatHistory } from '../../src/composables/useChatHistory'

const auth = {
  status: ref('authenticated'),
  authRound: ref(1),
}

const historyRevision = ref(0)
const requestMock = vi.mocked(requestChatSessions)

let scope: EffectScope | undefined

function session(id: string): ChatSessionSummary {
  return {
    session_id: id,
    created_at: '2026-11-29T01:00:00Z',
    last_active_at: '2026-11-29T01:05:00Z',
    expires_at: '2026-12-06T01:05:00Z',
    message_count: 2,
    last_message: `历史摘要 ${id}`,
  }
}

function list(
  ids: string[],
  page = 1,
  total = ids.length,
): ChatSessionList {
  return {
    items: ids.map(session),
    total,
    page,
    page_size: 20,
  }
}

function deferred<T>() {
  let resolve!: (value: T) => void

  const promise = new Promise<T>(res => {
    resolve = res
  })

  return { promise, resolve }
}

function createHistory() {
  scope = effectScope()

  return scope.run(() => useChatHistory())!
}

describe('P4-11 history list state', () => {
  beforeEach(() => {
    auth.status.value = 'authenticated'
    auth.authRound.value = 1
    historyRevision.value = 0
    requestMock.mockReset()
  })

  afterEach(() => {
    scope?.stop()
    scope = undefined
  })

  it('loads history after authenticated initialization', async () => {
    requestMock.mockResolvedValueOnce(list(['A', 'B']))

    const state = createHistory()

    await vi.waitFor(() => {
      expect(state.loading.value).toBe(false)
      expect(state.sessions.value).toHaveLength(2)
    })

    expect(state.sessions.value.map(s => s.session_id))
      .toEqual(['A', 'B'])
  })

  it('supports an empty list', async () => {
    requestMock.mockResolvedValueOnce(list([]))

    const state = createHistory()

    await vi.waitFor(() => {
      expect(state.loading.value).toBe(false)
    })

    expect(state.sessions.value).toEqual([])
    expect(state.error.value).toBe('')
    expect(state.hasMore.value).toBe(false)
  })

  it('supports retry after list loading fails', async () => {
    requestMock
      .mockRejectedValueOnce(new Error('network failure'))
      .mockResolvedValueOnce(list(['A']))

    const state = createHistory()

    await vi.waitFor(() => {
      expect(state.error.value).not.toBe('')
    })

    await state.refresh()

    expect(state.error.value).toBe('')
    expect(state.sessions.value).toHaveLength(1)
  })

  it('loads the next page and deduplicates session IDs', async () => {
    const firstPage = Array.from(
      { length: 20 },
      (_, index) => `session-${index + 1}`,
    )

    requestMock
      .mockResolvedValueOnce(list(firstPage, 1, 21))
      .mockResolvedValueOnce(list(['session-21'], 2, 21))

    const state = createHistory()

    await vi.waitFor(() => {
      expect(state.loading.value).toBe(false)
      expect(state.hasMore.value).toBe(true)
    })

    await state.loadMore()

    expect(state.sessions.value).toHaveLength(21)
    expect(state.sessions.value.at(-1)?.session_id)
      .toBe('session-21')

    expect(state.hasMore.value).toBe(false)
  })

  it('ignores an earlier list response after refresh', async () => {
    const first = deferred<ChatSessionList>()

    requestMock
      .mockReturnValueOnce(first.promise)
      .mockResolvedValueOnce(list(['B']))

    const state = createHistory()

    const signal = requestMock.mock.calls[0]![2]

    await state.refresh()

    expect(signal?.aborted).toBe(true)

    first.resolve(list(['A']))

    await first.promise
    await Promise.resolve()

    expect(state.sessions.value.map(s => s.session_id))
      .toEqual(['B'])
  })

  it('clears old history when the account changes', async () => {
    requestMock
      .mockResolvedValueOnce(list(['account-a']))
      .mockResolvedValueOnce(list(['account-b']))

    const state = createHistory()

    await vi.waitFor(() => {
      expect(state.sessions.value[0]?.session_id)
        .toBe('account-a')
    })

    auth.status.value = 'anonymous'

    expect(state.sessions.value).toEqual([])

    auth.authRound.value += 1
    auth.status.value = 'authenticated'

    await vi.waitFor(() => {
      expect(state.sessions.value[0]?.session_id)
        .toBe('account-b')
    })
  })

  it('ignores a late history list from the previous account', async () => {
    const first = deferred<ChatSessionList>()

    requestMock
      .mockReturnValueOnce(first.promise)
      .mockResolvedValueOnce(list(['account-b']))

    const state = createHistory()
    const signal = requestMock.mock.calls[0]![2]

    auth.status.value = 'anonymous'
    auth.authRound.value += 1
    auth.status.value = 'authenticated'

    await vi.waitFor(() => {
      expect(state.sessions.value[0]?.session_id)
        .toBe('account-b')
    })

    expect(signal?.aborted).toBe(true)

    first.resolve(list(['account-a']))

    await first.promise
    await Promise.resolve()

    expect(state.sessions.value.map(s => s.session_id))
      .toEqual(['account-b'])
  })

  it('refreshes the list after chat history changes', async () => {
    requestMock
      .mockResolvedValueOnce(list(['A']))
      .mockResolvedValueOnce(list(['B', 'A']))

    const state = createHistory()

    await vi.waitFor(() => {
      expect(state.sessions.value).toHaveLength(1)
    })

    historyRevision.value += 1

    await vi.waitFor(() => {
      expect(state.sessions.value).toHaveLength(2)
    })

    expect(state.sessions.value[0]?.session_id).toBe('B')
  })

  it('cancels pending requests when the view is disposed', async () => {
    const pending = deferred<ChatSessionList>()

    requestMock.mockReturnValueOnce(pending.promise)

    const state = createHistory()
    const signal = requestMock.mock.calls[0]![2]

    scope?.stop()

    expect(signal?.aborted).toBe(true)

    pending.resolve(list(['A']))

    await pending.promise
    await Promise.resolve()

    expect(state.sessions.value).toEqual([])
  })
})
