import { ref } from 'vue'
import {
  afterEach,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from 'vitest'
import { requestChat, requestChatStream } from '../../src/api/chat'
import { normalizeChatInteraction } from '../../src/api/chatInteraction'

const status = ref('authenticated')
const authRound = ref(1)

vi.mock('../../src/auth/useAuth', () => ({
  useAuth: () => ({ status, authRound }),
  invalidateAuthFromProtected401: vi.fn(),
}))

const encoder = new TextEncoder()
const fetchMock = vi.fn<typeof fetch>()

function frame(event: string, data: unknown) {
  return `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`
}

const meta = frame('meta', {
  session_id: 'session-a',
})

const finalData = {
  session_id: 'session-a',
  references: [{
    mentor_id: 12,
    mentor_name: 'Example mentor',
    field: 'research_directions',
    snippet: 'GIS',
    url: '/mentors/12',
    reason: 'Relevant research',
  }],
  no_relevant_info: false,
  degraded: [],
  interest_suggestions: ['人工智能'],
}

function response(text: string) {
  return new Response(text, {
    headers: {
      'Content-Type': 'text/event-stream; charset=utf-8',
    },
  })
}

beforeEach(() => {
  vi.stubEnv('MODE', 'development')
  vi.stubGlobal('fetch', fetchMock)
  fetchMock.mockReset()
  status.value = 'authenticated'
  authRound.value = 1
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
})

describe('P4-04 chat stream API integration', () => {
  it('delivers incremental text and completes without waiting for EOF', async () => {
    let source!: ReadableStreamDefaultController<Uint8Array>

    const cancel = vi.fn()

    const body = new ReadableStream<Uint8Array>({
      start(controller) {
        source = controller
      },
      cancel,
    })

    fetchMock.mockResolvedValue(new Response(body, {
      headers: {
        'Content-Type': 'text/event-stream; charset=utf-8',
      },
    }))

    const abort = new AbortController()

    const onSession = vi.fn()
    const onDelta = vi.fn()

    const pending = requestChatStream(
      { message: 'GIS mentors' },
      abort.signal,
      { onSession, onDelta },
    )

    const outcome = pending.then(
      value => ({ value }),
      error => ({ error }),
    )

    try {
      source.enqueue(encoder.encode(meta))

      source.enqueue(encoder.encode(
        frame('delta', { text: '地理' }),
      ))

      await vi.waitFor(() => {
        expect(onSession).toHaveBeenCalledWith('session-a')
        expect(onDelta).toHaveBeenCalledExactlyOnceWith('地理')
      })

      expect(cancel).not.toHaveBeenCalled()

      source.enqueue(encoder.encode(
        frame('delta', { text: '信息科学' }),
      ))

      await vi.waitFor(() => {
        expect(onDelta).toHaveBeenCalledTimes(2)
      })

      source.enqueue(encoder.encode(
        frame('done', finalData),
      ))

      // Deliberately leave the server stream open.
      // The client must finish upon receiving done.
      await vi.waitFor(() => {
        expect(cancel).toHaveBeenCalledTimes(1)
      })

      expect(await outcome).toEqual({
        value: {
          ...finalData,
          suggested_replies: [],
          reply_selection_mode: 'single',
        },
      })

      expect(onDelta.mock.calls).toEqual([
        ['地理'],
        ['信息科学'],
      ])

      expect(fetchMock.mock.calls[0][0])
        .toMatch(/\/api\/chat\/stream$/)
    } finally {
      abort.abort()
      await outcome
    }
  })

  it('rejects EOF without a done event', async () => {
    fetchMock.mockResolvedValue(response(
      meta + frame('delta', { text: 'Partial answer' }),
    ))

    const onDelta = vi.fn()

    await expect(requestChatStream(
      { message: 'GIS' },
      new AbortController().signal,
      {
        onSession: vi.fn(),
        onDelta,
      },
    )).rejects.toMatchObject({
      kind: 'protocol',
    })

    expect(onDelta).toHaveBeenCalledWith('Partial answer')
  })

  it('preserves stream-level generation errors', async () => {
    fetchMock.mockResolvedValue(response(
      meta +
      frame('delta', { text: 'Partial answer' }) +
      frame('error', {
        session_id: 'session-a',
        code: 'generation_failed',
        message: 'Generation interrupted',
        retryable: true,
      }),
    ))

    const onDelta = vi.fn()

    await expect(requestChatStream(
      { message: 'GIS' },
      new AbortController().signal,
      {
        onSession: vi.fn(),
        onDelta,
      },
    )).rejects.toMatchObject({
      name: 'ChatStreamError',
      streamCode: 'generation_failed',
      retryable: true,
    })

    expect(onDelta).toHaveBeenCalledWith('Partial answer')
  })

  it('never falls back to JSON chat after an HTTP failure', async () => {
    fetchMock.mockResolvedValue(new Response(
      JSON.stringify({
        code: 503,
        message: 'Service unavailable',
        data: {},
      }),
      {
        status: 503,
        headers: {
          'Content-Type': 'application/json',
        },
      },
    ))

    await expect(requestChatStream(
      { message: 'GIS' },
      new AbortController().signal,
      {
        onSession: vi.fn(),
        onDelta: vi.fn(),
      },
    )).rejects.toMatchObject({
      status: 503,
      kind: 'http',
    })

    expect(fetchMock).toHaveBeenCalledTimes(1)

    expect(fetchMock.mock.calls[0][0])
      .toMatch(/\/api\/chat\/stream$/)
  })
})

describe('issue 132 JSON and SSE reply consistency', () => {
  const reply = '完整回答与通用建议。'

  function jsonResponse(data: unknown) {
    return new Response(
      JSON.stringify({
        code: 0,
        message: 'ok',
        data,
      }),
      {
        status: 200,
        headers: {
          'Content-Type': 'application/json',
        },
      },
    )
  }

  const scenarios = [
    {
      answer_basis: 'general',
      no_relevant_info: false,
      references: [],
    },
    {
      answer_basis: 'general',
      no_relevant_info: true,
      references: [],
    },
    {
      answer_basis: 'clarification',
      no_relevant_info: false,
      references: [],
    },
    {
      answer_basis: 'clarification',
      no_relevant_info: true,
      references: [],
    },
    {
      answer_basis: 'knowledge_base',
      no_relevant_info: false,
      references: finalData.references,
    },
    {
      answer_basis: 'mixed',
      no_relevant_info: false,
      references: finalData.references,
    },
    {
      no_relevant_info: false,
      references: [],
    },
  ]

  for (const scenario of scenarios) {
    it(
      `preserves JSON/SSE semantics: ${scenario.answer_basis ?? 'legacy'}, ${scenario.no_relevant_info}`,
      async () => {
        const payload = {
          session_id: 'session-a',
          ...scenario,
          suggested_replies: ['继续了解', '换个方向'],
          interest_suggestions: [],
          degraded: [],
        }

        fetchMock.mockResolvedValueOnce(
          jsonResponse({
            ...payload,
            reply,
          }),
        )

        const json = await requestChat({
          message: '测试问题',
        })

        fetchMock.mockResolvedValueOnce(response(
          meta +
          frame('delta', { text: '完整回答' }) +
          frame('delta', { text: '与通用建议。' }) +
          frame('done', payload),
        ))

        let content = ''

        const sse = await requestChatStream(
          { message: '测试问题' },
          new AbortController().signal,
          {
            onSession: vi.fn(),
            onDelta: text => {
              content += text
            },
          },
        )

        expect(content).toBe(reply)
        expect(json.reply).toBe(reply)

        expect(json.session_id).toBe(sse.session_id)
        expect(json.references).toEqual(sse.references)

        expect(json.answer_basis)
          .toBe(sse.answer_basis)

        expect(json.no_relevant_info)
          .toBe(sse.no_relevant_info)

        expect(json.suggested_replies)
          .toEqual(sse.suggested_replies)

        expect(json.interest_suggestions)
          .toEqual(sse.interest_suggestions)

        expect(fetchMock).toHaveBeenCalledTimes(2)
      },
    )
  }

  for (const invalid of [
    {
      answer_basis: 'general',
      references: finalData.references,
      no_relevant_info: false,
    },
    {
      references: finalData.references,
      no_relevant_info: true,
    },
  ]) {
    it('rejects inconsistent metadata in both transports', async () => {
      const payload = {
        session_id: 'session-a',
        degraded: [],
        ...invalid,
      }

      fetchMock.mockResolvedValueOnce(
        jsonResponse({
          ...payload,
          reply,
        }),
      )

      await expect(requestChat({
        message: '测试问题',
      })).rejects.toMatchObject({
        kind: 'protocol',
      })

      fetchMock.mockResolvedValueOnce(response(
        meta +
        frame('delta', { text: reply }) +
        frame('done', payload),
      ))

      await expect(requestChatStream(
        { message: '测试问题' },
        new AbortController().signal,
        {
          onSession: vi.fn(),
          onDelta: vi.fn(),
        },
      )).rejects.toMatchObject({
        kind: 'protocol',
      })
    })
  }

  it('normalizes malformed suggestions consistently', async () => {
    const payload = {
      session_id: 'session-a',
      answer_basis: 'general',
      references: [],
      no_relevant_info: false,
      degraded: [],
      suggested_replies: [
        '继续',
        ' 继续 ',
        '',
        123,
        null,
        '换个方向',
      ],
    }

    fetchMock.mockResolvedValueOnce(
      jsonResponse({
        ...payload,
        reply,
      }),
    )

    const json = await requestChat({
      message: '测试问题',
    })

    fetchMock.mockResolvedValueOnce(response(
      meta +
      frame('delta', { text: reply }) +
      frame('done', payload),
    ))

    const sse = await requestChatStream(
      { message: '测试问题' },
      new AbortController().signal,
      {
        onSession: vi.fn(),
        onDelta: vi.fn(),
      },
    )

    expect(json.suggested_replies)
      .toEqual([])

    expect(sse.suggested_replies)
      .toEqual(json.suggested_replies)
  })
})

describe('P4-12-C JSON and SSE interaction parity', () => {
  it.each([
    {
      name: 'legacy response',
      fields: {},
      expected: {
        suggested_replies: [],
        reply_selection_mode: 'single',
        no_relevant_info: false,
      },
    },
    {
      name: 'missing mode',
      fields: {
        suggested_replies: ['继续了解'],
      },
      expected: {
        suggested_replies: ['继续了解'],
        reply_selection_mode: 'single',
        no_relevant_info: false,
      },
    },
    {
      name: 'multiple-choice exploration',
      fields: {
        suggested_replies: [
          '编程实现一个功能',
          ' 理解数学原理 ',
          '编程实现一个功能',
          '分析数据或实验现象',
        ],
        reply_selection_mode: 'multiple',
      },
      expected: {
        suggested_replies: [
          '编程实现一个功能',
          '理解数学原理',
          '分析数据或实验现象',
        ],
        reply_selection_mode: 'multiple',
        no_relevant_info: false,
      },
    },
    {
      name: 'invalid mode',
      fields: {
        suggested_replies: ['继续了解'],
        reply_selection_mode: 'invalid',
      },
      expected: {
        suggested_replies: [],
        reply_selection_mode: 'single',
        no_relevant_info: false,
      },
    },
    {
      name: 'no-result guidance',
      fields: {
        suggested_replies: ['换个方向', '补充条件'],
        reply_selection_mode: 'single',
        no_relevant_info: true,
      },
      expected: {
        suggested_replies: ['换个方向', '补充条件'],
        reply_selection_mode: 'single',
        no_relevant_info: true,
      },
    },
  ])('normalizes $name consistently', async ({ fields, expected }) => {
    const reply = '你希望进一步了解哪个研究方向？'

    const payload = {
      session_id: 'session-a',
      references: [],
      no_relevant_info: false,
      degraded: [],
      interest_suggestions: ['人工智能'],
      ...fields,
    }

    fetchMock.mockResolvedValueOnce(new Response(
      JSON.stringify({
        code: 0,
        message: 'ok',
        data: {
          ...payload,
          reply,
        },
      }),
      {
        headers: {
          'Content-Type': 'application/json',
        },
      },
    ))

    const json = await requestChat({
      message: '继续探索',
    })

    expect(json.reply).toBe(reply)
    expect(json.references).toEqual([])
    expect(json.interest_suggestions).toEqual(['人工智能'])
    expect(normalizeChatInteraction(json)).toEqual(expected)

    fetchMock.mockResolvedValueOnce(response(
      meta +
      frame('delta', { text: reply }) +
      frame('done', payload),
    ))

    const onDelta = vi.fn()

    const result = await requestChatStream(
      { message: '继续探索' },
      new AbortController().signal,
      {
        onSession: vi.fn(),
        onDelta,
      },
    )

    expect(onDelta).toHaveBeenCalledWith(reply)
    expect(result.references).toEqual([])
    expect(result.interest_suggestions).toEqual(['人工智能'])

    expect(normalizeChatInteraction(result)).toEqual(expected)

    expect(result.suggested_replies).toEqual(
      json.suggested_replies,
    )

    expect(result.reply_selection_mode).toBe(
      json.reply_selection_mode,
    )

    expect(result.no_relevant_info).toBe(
      json.no_relevant_info,
    )

    expect(fetchMock).toHaveBeenCalledTimes(2)
  })
})
