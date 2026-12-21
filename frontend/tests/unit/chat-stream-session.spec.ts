import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useChatSession } from '../../src/composables/useChatSession'
import { ApiError } from '../../src/api/request'
import { ChatStreamError } from '../../src/api/stream/chatStreamProtocol'
import type { ChatStreamDone } from '../../src/api/stream/chatStreamProtocol'
import type { ChatIncrementalHandlers } from '../../src/api/chat'

const { stream } = vi.hoisted(() => ({
  stream: vi.fn(),
}))

vi.mock('../../src/api/chat', () => ({
  requestChatStream: stream,
}))

const chat = useChatSession()

const done: ChatStreamDone = {
  session_id: 'session-a',
  references: [{
    mentor_id: 12,
    mentor_name: 'Example mentor',
    field: 'research_directions',
    snippet: 'GIS',
    reason: 'Relevant research',
    url: '/mentors/12',
  }],
  no_relevant_info: false,
  degraded: [],
}

function deferred() {
  let resolve!: (value: ChatStreamDone) => void
  let reject!: (reason: unknown) => void

  const promise = new Promise<ChatStreamDone>((yes, no) => {
    resolve = yes
    reject = no
  })

  return { promise, resolve, reject }
}

function assistant() {
  return chat.messages.value.at(-1)!
}

function handlers(): ChatIncrementalHandlers {
  return stream.mock.calls.at(-1)![2]
}

beforeEach(() => {
  chat.startNew()
  stream.mockReset()
})

afterEach(() => {
  chat.startNew()
})

describe('P4-04 incremental chat session', () => {
  it('renders deltas before completion and publishes final references', async () => {
    const pending = deferred()
    stream.mockReturnValue(pending.promise)

    const sending = chat.send('GIS mentors')

    expect(chat.loading.value).toBe(true)
    expect(assistant().status).toBe('loading')

    handlers().onSession('session-a')
    handlers().onDelta('地理')

    expect(assistant().content).toBe('地理')
    expect(assistant().references).toEqual([])

    handlers().onDelta('信息科学')

    expect(assistant().content).toBe('地理信息科学')
    expect(assistant().status).toBe('loading')

    pending.resolve(done)
    await sending

    expect(assistant().status).toBe('done')
    expect(assistant().references).toEqual(done.references)
    expect(chat.sessionId.value).toBe('session-a')
    expect(chat.loading.value).toBe(false)
  })

  it('stops immediately and ignores late deltas and completion', async () => {
    const pending = deferred()
    stream.mockReturnValue(pending.promise)

    const sending = chat.send('question')
    const oldHandlers = handlers()
    const signal = stream.mock.calls[0][1] as AbortSignal

    oldHandlers.onSession('session-a')
    oldHandlers.onDelta('partial')

    chat.stop()

    expect(signal.aborted).toBe(true)
    expect(chat.loading.value).toBe(false)
    expect(assistant().status).toBe('stopped')

    oldHandlers.onDelta(' late')
    pending.resolve(done)

    await sending

    expect(assistant().content).toBe('partial')
    expect(assistant().status).toBe('stopped')
    expect(assistant().references).toEqual([])
  })

  it('isolates old events when a new conversation starts', async () => {
    const first = deferred()
    const second = deferred()

    stream
      .mockReturnValueOnce(first.promise)
      .mockReturnValueOnce(second.promise)

    const sendingA = chat.send('old question')
    const oldHandlers = handlers()

    oldHandlers.onSession('session-a')
    oldHandlers.onDelta('old answer')

    chat.startNew()

    expect(chat.messages.value).toEqual([])
    expect(chat.sessionId.value).toBe('')

    const sendingB = chat.send('new question')
    const newHandlers = handlers()

    newHandlers.onSession('session-b')
    newHandlers.onDelta('new answer')

    oldHandlers.onSession('session-a')
    oldHandlers.onDelta('late answer')
    first.resolve(done)

    await sendingA

    expect(chat.loading.value).toBe(true)
    expect(chat.sessionId.value).toBe('session-b')
    expect(assistant().content).toBe('new answer')

    second.resolve({
      ...done,
      session_id: 'session-b',
    })

    await sendingB

    expect(chat.messages.value).toHaveLength(2)
    expect(assistant().status).toBe('done')
  })

  it('retries failed generation as a new attempt', async () => {
    const first = deferred()
    const second = deferred()

    stream
      .mockReturnValueOnce(first.promise)
      .mockReturnValueOnce(second.promise)

    const sending = chat.send('GIS question')

    handlers().onSession('session-a')
    handlers().onDelta('failed draft')

    first.reject(new ChatStreamError(
      'generation_failed',
      '生成中断，请重试',
      'session-a',
      true,
    ))

    await sending

    expect(assistant().status).toBe('error')
    expect(assistant().content).toBe('failed draft')
    expect(assistant().retryable).toBe(true)

    const retrying = chat.retry()

    expect(stream).toHaveBeenCalledTimes(2)
    expect(stream.mock.calls[1][0]).toEqual({
      message: 'GIS question',
      session_id: 'session-a',
    })

    expect(chat.messages.value).toHaveLength(2)
    expect(assistant().content).toBe('')

    handlers().onSession('session-a')
    handlers().onDelta('successful answer')
    second.resolve(done)

    await retrying

    expect(assistant().content).toBe('successful answer')
    expect(assistant().status).toBe('done')
  })

  it('clears an expired session before retrying HTTP 410', async () => {
    const first = deferred()
    stream.mockReturnValueOnce(first.promise)

    const sending = chat.send('first question')

    handlers().onSession('session-a')
    handlers().onDelta('first answer')
    first.resolve(done)

    await sending

    stream.mockRejectedValueOnce(
      new ApiError(410, 'Session expired'),
    )

    await chat.send('second question')

    expect(chat.sessionId.value).toBe('')
    expect(assistant().status).toBe('error')

    const next = deferred()
    stream.mockReturnValueOnce(next.promise)

    const retrying = chat.retry()

    expect(stream.mock.calls[2][0]).toEqual({
      message: 'second question',
    })

    handlers().onSession('session-b')
    handlers().onDelta('new answer')
    next.resolve({ ...done, session_id: 'session-b' })

    await retrying

    expect(chat.sessionId.value).toBe('session-b')
    expect(assistant().status).toBe('done')
  })

  it('does not retry a non-retryable stream error', async () => {
    stream.mockRejectedValue(
      new ChatStreamError(
        'internal_error',
        'Request rejected',
        'session-a',
        false,
      ),
    )

    await chat.send('question')
    await chat.retry()

    expect(assistant().status).toBe('error')
    expect(assistant().retryable).toBe(false)
    expect(stream).toHaveBeenCalledTimes(1)
  })

  it('preserves the no-relevant-information display', async () => {
    const pending = deferred()
    stream.mockReturnValue(pending.promise)

    const sending = chat.send('unrelated question')

    handlers().onSession('session-a')
    handlers().onDelta('知识库中暂无相关信息')

    pending.resolve({
      ...done,
      references: [],
      no_relevant_info: true,
    })

    await sending

    expect(assistant().status).toBe('done')
    expect(assistant().noRelevantInfo).toBe(true)
    expect(assistant().content).toBe('知识库中暂无相关信息')
    expect(assistant().references).toEqual([])
  })

  it('removes incomplete content when reference visibility changes', async () => {
    const pending = deferred()
    stream.mockReturnValue(pending.promise)

    const sending = chat.send('question')

    handlers().onSession('session-a')
    handlers().onDelta('draft with withdrawn mentor')

    pending.reject(new ChatStreamError(
      'visibility_changed',
      '引用的导师条目已下架，请重新提问',
      'session-a',
      true,
    ))

    await sending

    expect(assistant().status).toBe('error')
    expect(assistant().content).toBe('')
    expect(assistant().references).toEqual([])
  })
})

describe('issue 132 reply strategy session', () => {
  it.each([
    ['general', false],
    ['general', true],
    ['clarification', false],
    ['clarification', true],
  ] as const)(
    'preserves %s body with retrieval flag %s',
    async (basis, noRelevantInfo) => {
      const pending = deferred()

      stream.mockReturnValue(pending.promise)

      const sending = chat.send('怎么联系导师')

      handlers().onSession('session-a')
      handlers().onDelta('当前资料覆盖有限。')
      handlers().onDelta('可以先准备个人介绍。')

      pending.resolve({
        ...done,
        references: [],
        answer_basis: basis,
        no_relevant_info: noRelevantInfo,
        suggested_replies: [
          '帮我写个人介绍',
          '换个方向',
        ],
      })

      await sending

      expect(assistant()).toMatchObject({
        status: 'done',
        content: '当前资料覆盖有限。可以先准备个人介绍。',
        references: [],
        answerBasis: basis,
        noRelevantInfo,
        suggestedReplies: [
          '帮我写个人介绍',
          '换个方向',
        ],
      })
    },
  )

  it('preserves mixed answers and references', async () => {
    const pending = deferred()

    stream.mockReturnValue(pending.promise)

    const sending = chat.send('推荐导师并给出联系建议')

    handlers().onSession('session-a')
    handlers().onDelta('知识库事实与通用建议')

    pending.resolve({
      ...done,
      answer_basis: 'mixed',
    })

    await sending

    expect(assistant()).toMatchObject({
      status: 'done',
      answerBasis: 'mixed',
      references: done.references,
      content: '知识库事实与通用建议',
      noRelevantInfo: false,
    })
  })

  it('preserves ordinary legacy content without inferring a basis', async () => {
    const pending = deferred()

    stream.mockReturnValue(pending.promise)

    const sending = chat.send('question')

    handlers().onSession('session-a')
    handlers().onDelta('普通正文')

    pending.resolve({
      ...done,
      references: [],
      no_relevant_info: false,
    })

    await sending

    expect(assistant().content).toBe('普通正文')
    expect(assistant().answerBasis).toBeUndefined()
    expect(assistant().noRelevantInfo).toBe(false)
  })

  it('forwards punctuation as an ordinary user message', async () => {
    const pending = deferred()

    stream.mockReturnValue(pending.promise)

    const sending = chat.send('。')

    expect(stream.mock.calls[0][0]).toEqual({
      message: '。',
    })

    handlers().onSession('session-a')
    handlers().onDelta('你想继续了解哪一方面？')

    pending.resolve({
      ...done,
      references: [],
      no_relevant_info: false,
      answer_basis: 'clarification',
    })

    await sending

    expect(assistant().answerBasis).toBe('clarification')
    expect(assistant().content)
      .toBe('你想继续了解哪一方面？')
  })

  it('preserves explicit pre-stream failure and allows retry', async () => {
    stream.mockRejectedValueOnce(
      new ApiError(
        503,
        '暂时无法理解你的问题，请换个说法或重试',
        'http',
      ),
    )

    await chat.send('？')

    expect(assistant()).toMatchObject({
      status: 'error',
      content: '',
      references: [],
      noRelevantInfo: false,
      retryable: true,
      error: '暂时无法理解你的问题，请换个说法或重试',
    })

    const pending = deferred()
    stream.mockReturnValueOnce(pending.promise)

    const retrying = chat.retry()

    expect(stream.mock.calls[1][0]).toEqual({
      message: '？',
    })

    handlers().onSession('session-b')
    handlers().onDelta('你想了解什么？')

    pending.resolve({
      ...done,
      session_id: 'session-b',
      references: [],
      no_relevant_info: false,
      answer_basis: 'clarification',
    })

    await retrying

    expect(assistant().status).toBe('done')
    expect(assistant().content).toBe('你想了解什么？')
    expect(chat.messages.value).toHaveLength(2)
  })
})

describe('P4-12-C send acceptance', () => {
  it('accepts synchronously after adding messages and locking generation', async () => {
    const pending = deferred()
    stream.mockReturnValue(pending.promise)

    let acceptedState: {
      loading: boolean
      roles: string[]
      requestCount: number
    } | undefined

    const onAccepted = vi.fn(() => {
      acceptedState = {
        loading: chat.loading.value,
        roles: chat.messages.value.map(message => message.role),
        requestCount: stream.mock.calls.length,
      }
    })

    const sending = chat.send('GIS mentors', { onAccepted })

    expect(onAccepted).toHaveBeenCalledTimes(1)
    expect(acceptedState).toEqual({
      loading: true,
      roles: ['user', 'assistant'],
      requestCount: 0,
    })

    expect(stream).toHaveBeenCalledTimes(1)

    pending.resolve(done)
    await sending

    expect(onAccepted).toHaveBeenCalledTimes(1)
  })

  it('does not accept an empty or whitespace-only message', async () => {
    const onAccepted = vi.fn()

    expect(
      await chat.send('   ', { onAccepted }),
    ).toBeUndefined()

    expect(onAccepted).not.toHaveBeenCalled()
    expect(stream).not.toHaveBeenCalled()
    expect(chat.messages.value).toEqual([])
  })

  it('rejects duplicate submissions while generation is locked', async () => {
    const pending = deferred()
    stream.mockReturnValue(pending.promise)

    const firstAccepted = vi.fn()
    const secondAccepted = vi.fn()

    const first = chat.send('first option', {
      onAccepted: firstAccepted,
    })

    const second = chat.send('second option', {
      onAccepted: secondAccepted,
    })

    expect(await second).toBeUndefined()
    expect(firstAccepted).toHaveBeenCalledTimes(1)
    expect(secondAccepted).not.toHaveBeenCalled()
    expect(stream).toHaveBeenCalledTimes(1)
    expect(chat.messages.value).toHaveLength(2)

    pending.resolve(done)
    await first
  })

  it('rejects sending during history loading', async () => {
    const onAccepted = vi.fn()

    chat.historyLoading.value = true

    expect(
      await chat.send('question', { onAccepted }),
    ).toBeUndefined()

    expect(onAccepted).not.toHaveBeenCalled()
    expect(stream).not.toHaveBeenCalled()
    expect(chat.messages.value).toEqual([])
  })

  it('rejects sending while history has an unresolved error', async () => {
    const onAccepted = vi.fn()

    chat.historyError.value = 'History unavailable'

    expect(
      await chat.send('question', { onAccepted }),
    ).toBeUndefined()

    expect(onAccepted).not.toHaveBeenCalled()
    expect(stream).not.toHaveBeenCalled()
    expect(chat.messages.value).toEqual([])
  })

  it('accepts only once even when the request subsequently fails', async () => {
    const onAccepted = vi.fn()

    stream.mockRejectedValueOnce(
      new Error('Network unavailable'),
    )

    await chat.send('selected option', { onAccepted })

    expect(onAccepted).toHaveBeenCalledTimes(1)
    expect(assistant().status).toBe('error')

    expect(chat.messages.value.at(-2)?.content).toBe(
      'selected option',
    )
  })

  it('retries accepted text without calling the old acceptance callback', async () => {
    const onAccepted = vi.fn()
    const text = '我选择：人工智能；地理信息科学'

    stream
      .mockRejectedValueOnce(new Error('Network unavailable'))
      .mockResolvedValueOnce(done)

    await chat.send(text, { onAccepted })

    expect(assistant().status).toBe('error')

    await chat.retry()

    expect(stream).toHaveBeenCalledTimes(2)
    expect(stream.mock.calls[0][0].message).toBe(text)
    expect(stream.mock.calls[1][0].message).toBe(text)
    expect(onAccepted).toHaveBeenCalledTimes(1)
    expect(assistant().status).toBe('done')
  })
})

describe('P4-12-C interaction message state', () => {
  const options = [
    '编程实现一个功能',
    '理解数学原理',
    '分析数据或实验现象',
  ]

  const guidanceDone: ChatStreamDone = {
    ...done,
    references: [],
    no_relevant_info: false,
    suggested_replies: options,
    reply_selection_mode: 'multiple',
  }

  it('publishes options only after successful completion', async () => {
    const pending = deferred()
    stream.mockReturnValue(pending.promise)

    const sending = chat.send('探索研究兴趣')

    handlers().onSession('session-a')
    handlers().onDelta('哪些体验让你更想继续探索？')

    expect(assistant().status).toBe('loading')
    expect(assistant().suggestedReplies).toEqual([])

    pending.resolve(guidanceDone)
    await sending

    expect(assistant()).toMatchObject({
      status: 'done',
      content: '哪些体验让你更想继续探索？',
      suggestedReplies: options,
      replySelectionMode: 'multiple',
      noRelevantInfo: false,
      references: [],
    })
  })

  it('does not publish late options after stopping generation', async () => {
    const pending = deferred()
    stream.mockReturnValue(pending.promise)

    const sending = chat.send('探索研究兴趣')

    handlers().onSession('session-a')
    handlers().onDelta('部分回复')

    chat.stop()

    pending.resolve(guidanceDone)
    await sending

    expect(assistant()).toMatchObject({
      status: 'stopped',
      suggestedReplies: [],
      content: '部分回复',
    })
  })

  it('keeps options empty after a failed request', async () => {
    stream.mockRejectedValueOnce(
      new Error('Network unavailable'),
    )

    await chat.send('探索研究兴趣')

    expect(assistant()).toMatchObject({
      status: 'error',
      suggestedReplies: [],
      replySelectionMode: 'single',
    })
  })

  it('keeps the previous completed question when sending a reply', async () => {
    stream.mockImplementationOnce(
      async (_input, _signal, handlers) => {
        handlers.onSession('session-a')
        handlers.onDelta('请选择感兴趣的经历')
        return guidanceDone
      },
    )

    await chat.send('探索研究兴趣')

    const previous = assistant()
    const pending = deferred()

    stream.mockReturnValueOnce(pending.promise)

    const sending = chat.send(
      '我选择：编程实现一个功能；分析数据或实验现象',
    )

    expect(previous.suggestedReplies).toEqual(options)
    expect(previous.status).toBe('done')
    expect(assistant().status).toBe('loading')
    expect(assistant().suggestedReplies).toEqual([])

    pending.resolve(done)
    await sending

    expect(chat.messages.value).toHaveLength(4)
  })
})
