import {
  computed,
  onScopeDispose,
  ref,
  watch,
} from 'vue'

import {
  HISTORY_LIST_PAGE_SIZE,
  requestChatSessions,
  type ChatSessionSummary,
} from '../api/chatHistory'

import { ApiError } from '../api/request'
import { isSampleMode } from '../api/mode'
import { useAuth } from '../auth/useAuth'
import { useChatSession } from './useChatSession'

/**
 * P4-11: history list state belongs to the current view
 * and authenticated identity.
 */
export function useChatHistory() {
  const auth = useAuth()
  const { historyRevision } = useChatSession()

  const sessions = ref<ChatSessionSummary[]>([])
  const loading = ref(false)
  const error = ref('')
  const total = ref(0)
  const page = ref(0)

  const sampleMode = isSampleMode()

  let requestId = 0
  let currentAbort: AbortController | null = null

  const hasMore = computed(() =>
    page.value * HISTORY_LIST_PAGE_SIZE < total.value,
  )

  function cancel() {
    requestId += 1

    const abort = currentAbort
    currentAbort = null

    loading.value = false
    abort?.abort()
  }

  function reset() {
    cancel()

    sessions.value = []
    total.value = 0
    page.value = 0
    error.value = ''
  }

  async function load(targetPage: number, append: boolean) {
    if (
      sampleMode ||
      auth.status.value !== 'authenticated'
    ) {
      return
    }

    cancel()

    const ticket = ++requestId
    const identityRound = auth.authRound.value
    const abort = new AbortController()

    currentAbort = abort
    loading.value = true
    error.value = ''

    const isCurrent = () =>
      ticket === requestId &&
      !abort.signal.aborted &&
      auth.authRound.value === identityRound &&
      auth.status.value === 'authenticated'

    try {
      const data = await requestChatSessions(
        targetPage,
        HISTORY_LIST_PAGE_SIZE,
        abort.signal,
      )

      if (!isCurrent()) return

      // Remove duplicated IDs if the server's ordering
      // changes between two list page requests.
      const merged = append
        ? [...sessions.value, ...data.items]
        : data.items

      const unique = new Map<string, ChatSessionSummary>()

      for (const session of merged) {
        unique.set(session.session_id, session)
      }

      sessions.value = [...unique.values()]
      total.value = data.total
      page.value = data.page
    } catch (cause) {
      if (!isCurrent()) return

      if (cause instanceof ApiError) {
        if (cause.kind === 'timeout') {
          error.value = '历史列表加载超时，请重试。'
        } else if (cause.kind === 'network') {
          error.value = '网络连接失败，无法加载历史列表。'
        } else if (cause.status >= 500) {
          error.value = '历史列表服务暂时不可用，请重试。'
        } else {
          error.value = '历史列表加载失败，请重试。'
        }
      } else {
        error.value = '历史列表加载失败，请重试。'
      }
    } finally {
      if (currentAbort === abort) {
        currentAbort = null
        loading.value = false
      }
    }
  }

  function refresh() {
    return load(1, false)
  }

  function loadMore() {
    if (loading.value || !hasMore.value) return

    return load(page.value + 1, true)
  }

  // Immediately clear previous-account data before
  // starting any request for a new identity.
  watch(
    [auth.authRound, auth.status],
    () => {
      reset()

      if (auth.status.value === 'authenticated') {
        void refresh()
      }
    },
    {
      immediate: true,
      flush: 'sync',
    },
  )

  watch(historyRevision, () => {
    if (auth.status.value === 'authenticated') {
      void refresh()
    }
  })

  onScopeDispose(() => cancel())

  return {
    sessions,
    loading,
    error,
    total,
    hasMore,
    sampleMode,
    refresh,
    loadMore,
  }
}
