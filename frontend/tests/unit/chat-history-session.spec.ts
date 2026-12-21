import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'

vi.mock('../../src/api/chat', () => ({
  requestChatStream: vi.fn(),
}))

vi.mock('../../src/api/chatHistory', () => ({
  requestAllChatHistory: vi.fn(),
}))

vi.mock('../../src/auth/useAuth', () => ({
  useAuth: () => auth,
}))

import { requestChatStream } from '../../src/api/chat'
import {
  requestAllChatHistory,
  type HistoryMessage,
} from '../../src/api/chatHistory'

import type { ChatReference } from '../../src/api/types'
import type { ChatStreamDone } from '../../src/api/stream/chatStreamProtocol'
import { ApiError } from '../../src/api/request'
import { useChatSession } from '../../src/composables/useChatSession'

const auth = {
  status: ref('authenticated'),
  authRound: ref(1),
}

const historyMock = vi.mocked(requestAllChatHistory)
const streamMock = vi.mocked(requestChatStream)

const reference: ChatReference = {
  mentor_id: 12,
  mentor_name: '测试导师',
  field: 'research_directions',
  snippet: '研究方向：计算机体系结构',
  url: '/mentors/12',
  reason: '与研究方向一致',
}

function history(label: string): HistoryMessage[] {
  return [
    {
      id: 101,
      role: 'user',
      content: `${label}的问题`,
      citations: [],
      created_at: '2026-11-29T01:00:00Z',
    },
    {
      id: 102,
      role: 'assistant',
      content: `${label}的**回答**`,
      citations: [reference],
      created_at: '2026-11-29T01:01:00Z',
    },
  ]
}

function done(sessionId: string): ChatStreamDone {
  return {
    session_id: sessionId,
    references: [],
    no_relevant_info: false,
    degraded: [],
  }
}

function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (error: unknown) => void

  const promise = new Promise<T>((res, rej) => {
    resolve = res
    reject = rej
  })

  return { promise, resolve, reject }
}

describe('P4-11 history restoration', () => {
  const chat = useChatSession()

  beforeEach(() => {
    chat.startNew()
    auth.status.value = 'authenticated'
    auth.authRound.value = 1
    historyMock.mockReset()
    streamMock.mockReset()
  })

  it('restores messages, citations and original session ID', async () => {
    historyMock.mockResolvedValueOnce(history('A'))

    expect(await chat.openHistory('session-a')).toBe(true)

    expect(chat.sessionId.value).toBe('session-a')
    expect(chat.messages.value).toHaveLength(2)

    expect(chat.messages.value[0]).toMatchObject({
      id: 'history-101',
      role: 'user',
      content: 'A的问题',
      status: 'done',
    })

    expect(chat.messages.value[1]).toMatchObject({
      id: 'history-102',
      role: 'assistant',
      content: 'A的**回答**',
      references: [reference],
      status: 'done',
    })
  })

  it('continues the original server-side session', async () => {
    historyMock.mockResolvedValueOnce(history('A'))
    await chat.openHistory('session-a')

    streamMock.mockImplementationOnce(
      async (input, _signal, handlers) => {
        expect(input).toEqual({
          message: '继续提问',
          session_id: 'session-a',
        })

        handlers.onSession('session-a')
        handlers.onDelta('新的回答')

        return done('session-a')
      },
    )

    await chat.send('继续提问')

    expect(chat.sessionId.value).toBe('session-a')
    expect(chat.messages.value).toHaveLength(4)
    expect(chat.messages.value.at(-1)?.content).toBe('新的回答')
  })

  it('blocks sending while history is loading', async () => {
    const pending = deferred<HistoryMessage[]>()

    historyMock.mockReturnValueOnce(pending.promise)

    const opening = chat.openHistory('session-a')

    expect(chat.historyLoading.value).toBe(true)

    await chat.send('不应该发送的问题')

    expect(streamMock).not.toHaveBeenCalled()

    pending.resolve(history('A'))

    expect(await opening).toBe(true)
    expect(chat.historyLoading.value).toBe(false)
  })

  it('ignores a late response after selecting another session', async () => {
    const first = deferred<HistoryMessage[]>()

    historyMock
      .mockReturnValueOnce(first.promise)
      .mockResolvedValueOnce(history('B'))

    const openingA = chat.openHistory('session-a')
    const signalA = historyMock.mock.calls[0]![1]

    expect(await chat.openHistory('session-b')).toBe(true)
    expect(signalA.aborted).toBe(true)

    first.resolve(history('A'))

    expect(await openingA).toBe(false)
    expect(chat.sessionId.value).toBe('session-b')
    expect(chat.messages.value[0]?.content).toBe('B的问题')
  })

  it('cancels history when starting a new conversation', async () => {
    const pending = deferred<HistoryMessage[]>()

    historyMock.mockReturnValueOnce(pending.promise)

    const opening = chat.openHistory('session-a')
    const signal = historyMock.mock.calls[0]![1]

    chat.startNew()

    expect(signal.aborted).toBe(true)

    pending.resolve(history('A'))

    expect(await opening).toBe(false)
    expect(chat.messages.value).toEqual([])
    expect(chat.sessionId.value).toBe('')
    expect(chat.historyLoading.value).toBe(false)
  })

  it('rejects history belonging to an older identity round', async () => {
    const pending = deferred<HistoryMessage[]>()

    historyMock.mockReturnValueOnce(pending.promise)

    const opening = chat.openHistory('session-a')

    auth.authRound.value += 1
    chat.startNew()

    pending.resolve(history('A'))

    expect(await opening).toBe(false)
    expect(chat.messages.value).toEqual([])
    expect(chat.sessionId.value).toBe('')
    expect(chat.historyError.value).toBe('')
  })

  it('allows retry after a recoverable history failure', async () => {
    historyMock
      .mockRejectedValueOnce(
        new ApiError(503, '服务暂不可用', 'http'),
      )
      .mockResolvedValueOnce(history('A'))

    expect(await chat.openHistory('session-a')).toBe(false)

    expect(chat.historyError.value).not.toBe('')
    expect(chat.historyRetryable.value).toBe(true)
    expect(chat.historyTargetId.value).toBe('session-a')

    await chat.send('不能在失败状态发送')
    expect(streamMock).not.toHaveBeenCalled()

    expect(await chat.retryHistory()).toBe(true)
    expect(chat.historyError.value).toBe('')
    expect(chat.sessionId.value).toBe('session-a')
  })

  it('handles expired history without retrying the invalid session', async () => {
    historyMock.mockRejectedValueOnce(
      new ApiError(410, '会话已失效', 'http'),
    )

    expect(await chat.openHistory('session-a')).toBe(false)
    expect(chat.historyError.value).toContain('已过期')
    expect(chat.historyRetryable.value).toBe(false)
    expect(chat.sessionId.value).toBe('')

    expect(await chat.retryHistory()).toBe(false)
    expect(historyMock).toHaveBeenCalledTimes(1)
  })

  it('handles forbidden history without exposing old messages', async () => {
    historyMock
      .mockResolvedValueOnce(history('A'))
      .mockRejectedValueOnce(
        new ApiError(403, '无权访问', 'http'),
      )

    await chat.openHistory('session-a')

    expect(await chat.openHistory('session-b')).toBe(false)
    expect(chat.historyError.value).toContain('无法访问')
    expect(chat.historyRetryable.value).toBe(false)
    expect(chat.messages.value).toEqual([])
    expect(chat.sessionId.value).toBe('')
  })

  it('cancels streaming before restoring another conversation', async () => {
    const pending = deferred<ChatStreamDone>()

    streamMock.mockReturnValueOnce(pending.promise)

    const sending = chat.send('旧会话问题')

    const [, signal, handlers] = streamMock.mock.calls[0]!

    handlers.onSession('old-session')
    handlers.onDelta('旧会话草稿')

    historyMock.mockResolvedValueOnce(history('B'))

    await chat.openHistory('session-b')

    expect(signal.aborted).toBe(true)

    handlers.onDelta('迟到的旧正文')
    pending.resolve(done('old-session'))

    await sending

    expect(chat.sessionId.value).toBe('session-b')
    expect(chat.messages.value).toHaveLength(2)
    expect(chat.messages.value[1]?.content).toBe('B的**回答**')
    expect(chat.loading.value).toBe(false)
  })

  it('isolates previous messages when continuation expires', async () => {
    historyMock.mockResolvedValueOnce(history('A'))

    await chat.openHistory('session-a')

    streamMock.mockRejectedValueOnce(
      new ApiError(410, '会话已失效', 'http'),
    )

    await chat.send('续聊问题')

    expect(chat.sessionId.value).toBe('')
    expect(chat.messages.value).toHaveLength(2)
    expect(chat.messages.value[0]?.content).toBe('续聊问题')
    expect(chat.messages.value[1]?.status).toBe('error')
    expect(chat.messages.value[1]?.error).toContain('失效')

    streamMock.mockImplementationOnce(
      async (input, _signal, handlers) => {
        expect(input.session_id).toBeUndefined()

        handlers.onSession('new-session')
        handlers.onDelta('新会话回答')

        return done('new-session')
      },
    )

    await chat.retry()

    expect(chat.sessionId.value).toBe('new-session')
    expect(chat.messages.value).toHaveLength(2)
  })
})

describe('Issue #131 conversation title integration', () => {
  const chat = useChatSession()

  beforeEach(() => {
    chat.startNew()
    auth.status.value = 'authenticated'
    auth.authRound.value = 1
    historyMock.mockReset()
    streamMock.mockReset()
  })

  it('uses the default title for a new conversation', () => {
    expect(chat.title.value).toBe('新对话')
  })

  it('skips invalid questions when restoring history', async () => {
    const rows = history('A')

    historyMock.mockResolvedValueOnce([
      { ...rows[0]!, content: '。' },
      { ...rows[1]! },
      {
        ...rows[0]!,
        id: 103,
        content: '  计算机视觉\n研究方向  ',
      },
    ])

    expect(await chat.openHistory('session-a')).toBe(true)

    expect(chat.title.value).toBe('计算机视觉 研究方向')
  })

  it('uses the 30 code point rule for restored conversations', async () => {
    const rows = history('A')

    rows[0]!.content = '中'.repeat(29) + '😀文'

    historyMock.mockResolvedValueOnce(rows)

    await chat.openHistory('session-a')

    expect(chat.title.value).toBe('中'.repeat(29) + '😀…')
  })

  it('keeps the original title after sending and retrying', async () => {
    historyMock.mockResolvedValueOnce(history('A'))

    await chat.openHistory('session-a')

    expect(chat.title.value).toBe('A的问题')

    streamMock.mockRejectedValueOnce(
      new ApiError(503, '服务暂不可用', 'http'),
    )

    await chat.send('新的问题')

    expect(chat.title.value).toBe('A的问题')

    streamMock.mockResolvedValueOnce(done('session-a'))

    await chat.retry()

    expect(chat.title.value).toBe('A的问题')
    expect(chat.sessionId.value).toBe('session-a')
  })

  it('clears the previous title when starting a new conversation', async () => {
    historyMock.mockResolvedValueOnce(history('A'))

    await chat.openHistory('session-a')

    expect(chat.title.value).toBe('A的问题')

    chat.startNew()

    expect(chat.title.value).toBe('新对话')
  })
})

describe('issue 132 reply metadata history restoration', () => {
  const chat = useChatSession()

  beforeEach(() => {
    chat.startNew()
    auth.status.value = 'authenticated'
    auth.authRound.value = 1
    historyMock.mockReset()
    streamMock.mockReset()
  })

  it.each([
    ['general', true],
    ['general', false],
    ['clarification', true],
    ['clarification', false],
  ] as const)(
    'restores %s with retrieval flag %s',
    async (basis, noRelevantInfo) => {
      const rows = history('A')

      rows[1] = {
        ...rows[1]!,
        content: '完整历史正文与**Markdown**',
        citations: [],
        answer_basis: basis,
        no_relevant_info: noRelevantInfo,
        suggested_replies: ['继续', '换个方向'],
      }

      historyMock.mockResolvedValueOnce(rows)

      expect(await chat.openHistory('session-a')).toBe(true)

      expect(chat.messages.value.at(-1)).toMatchObject({
        content: '完整历史正文与**Markdown**',
        answerBasis: basis,
        noRelevantInfo,
        suggestedReplies: ['继续', '换个方向'],
        references: [],
        status: 'done',
      })
    },
  )

  it('restores mixed responses with original citations', async () => {
    const rows = history('A')

    rows[1] = {
      ...rows[1]!,
      answer_basis: 'mixed',
      no_relevant_info: false,
    }

    historyMock.mockResolvedValueOnce(rows)

    await chat.openHistory('session-a')

    expect(chat.messages.value.at(-1)).toMatchObject({
      content: 'A的**回答**',
      answerBasis: 'mixed',
      references: [reference],
    })
  })

  it('preserves legacy history with no metadata or citations', async () => {
    const rows = history('A')

    rows[1] = {
      ...rows[1]!,
      content: '历史中保留的普通回复',
      citations: null,
    }

    historyMock.mockResolvedValueOnce(rows)

    await chat.openHistory('session-a')

    const restored = chat.messages.value.at(-1)!

    expect(restored.content).toBe('历史中保留的普通回复')
    expect(restored.answerBasis).toBeUndefined()
    expect(restored.noRelevantInfo).toBe(false)
    expect(restored.references).toEqual([])
  })

  it('restores legacy citations without inventing new metadata', async () => {
    historyMock.mockResolvedValueOnce(history('A'))

    await chat.openHistory('session-a')

    expect(chat.messages.value.at(-1)).toMatchObject({
      answerBasis: 'knowledge_base',
      noRelevantInfo: false,
      references: [reference],
      suggestedReplies: [],
    })
  })

  it('continues a restored conversation using the same session', async () => {
    const rows = history('A')

    rows[1] = {
      ...rows[1]!,
      content: '还需要了解什么？',
      citations: [],
      answer_basis: 'clarification',
      suggested_replies: ['继续推荐'],
    }

    historyMock.mockResolvedValueOnce(rows)

    await chat.openHistory('session-a')

    streamMock.mockImplementationOnce(
      async (input, _signal, handlers) => {
        expect(input).toEqual({
          message: '好',
          session_id: 'session-a',
        })

        handlers.onSession('session-a')
        handlers.onDelta('继续当前对话')

        return {
          ...done('session-a'),
          answer_basis: 'general',
        }
      },
    )

    await chat.send('好')

    expect(chat.messages.value).toHaveLength(4)
    expect(chat.messages.value.at(-1)).toMatchObject({
      content: '继续当前对话',
      answerBasis: 'general',
    })
  })
})

describe('P4-12-C interaction history restoration', () => {
  const chat = useChatSession()

  beforeEach(() => {
    chat.startNew()
    auth.status.value = 'authenticated'
    auth.authRound.value = 1
    historyMock.mockReset()
    streamMock.mockReset()
  })

  it('restores multiple-choice options and exploration content', async () => {
    const rows = history('A')

    rows[1] = {
      ...rows[1],
      citations: [],
      content: '哪些体验让你更想继续探索？',
      suggested_replies: [
        '编程实现一个功能',
        '分析数据或实验现象',
      ],
      reply_selection_mode: 'multiple',
      no_relevant_info: false,
    }

    historyMock.mockResolvedValueOnce(rows)

    expect(await chat.openHistory('session-a')).toBe(true)

    expect(chat.messages.value.at(-1)).toMatchObject({
      content: '哪些体验让你更想继续探索？',
      suggestedReplies: [
        '编程实现一个功能',
        '分析数据或实验现象',
      ],
      replySelectionMode: 'multiple',
      noRelevantInfo: false,
      references: [],
      status: 'done',
    })
  })

  it('restores the explicit no-result flag', async () => {
    const rows = history('A')

    rows[1] = {
      ...rows[1],
      citations: [],
      content: '知识库中暂无相关信息',
      suggested_replies: ['换个方向', '补充条件'],
      reply_selection_mode: 'single',
      no_relevant_info: true,
    }

    historyMock.mockResolvedValueOnce(rows)

    await chat.openHistory('session-a')

    expect(chat.messages.value.at(-1)).toMatchObject({
      noRelevantInfo: true,
      suggestedReplies: ['换个方向', '补充条件'],
      replySelectionMode: 'single',
    })
  })

  it('provides safe defaults for old history messages', async () => {
    historyMock.mockResolvedValueOnce(history('A'))

    await chat.openHistory('session-a')

    for (const message of chat.messages.value) {
      expect(message.suggestedReplies).toEqual([])
      expect(message.replySelectionMode).toBe('single')
      expect(message.noRelevantInfo).toBe(false)
    }
  })

  it('clears previous interaction data when starting a new conversation', async () => {
    const rows = history('A')

    rows[1] = {
      ...rows[1],
      suggested_replies: ['继续了解'],
      reply_selection_mode: 'single',
    }

    historyMock.mockResolvedValueOnce(rows)

    await chat.openHistory('session-a')

    expect(
      chat.messages.value.at(-1)?.suggestedReplies,
    ).toEqual(['继续了解'])

    chat.startNew()

    expect(chat.messages.value).toEqual([])
    expect(chat.sessionId.value).toBe('')
  })
})
