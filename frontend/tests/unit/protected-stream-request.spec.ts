import { ref } from 'vue'
import {
  afterEach,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from 'vitest'

import { protectedStreamRequest } from '../../src/auth/protectedRequest'
import type { ChatSseFrame } from '../../src/api/stream/chatSseParser'

const status = ref('authenticated')
const authRound = ref(1)
const invalidate = vi.fn()

vi.mock('../../src/auth/useAuth', () => ({
  useAuth: () => ({ status, authRound }),
  invalidateAuthFromProtected401: (round: number) => {
    invalidate(round)
  },
}))

const encoder = new TextEncoder()

const fetchMock = vi.fn<typeof fetch>()

function frame(event: string, data: unknown) {
  return `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`
}

function sseResponse(...chunks: string[]) {
  return new Response(
    new ReadableStream<Uint8Array>({
      start(controller) {
        for (const chunk of chunks) {
          controller.enqueue(encoder.encode(chunk))
        }
        controller.close()
      },
    }),
    {
      status: 200,
      headers: {
        'Content-Type': 'text/event-stream; charset=utf-8',
      },
    },
  )
}

function httpError(code: number) {
  return new Response(
    JSON.stringify({
      code,
      message: 'Request failed',
      data: {},
    }),
    {
      status: code,
      headers: {
        'Content-Type': 'application/json',
      },
    },
  )
}

const options = {
  method: 'POST',
  body: JSON.stringify({ message: 'GIS' }),
}

beforeEach(() => {
  status.value = 'authenticated'
  authRound.value = 1
  invalidate.mockReset()
  fetchMock.mockReset()

  vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

describe('protected SSE request', () => {
  it('uses same-origin credentials and delivers frames', async () => {
    fetchMock.mockResolvedValue(
      sseResponse(
        frame('meta', { session_id: 'a' }),
        frame('delta', { text: 'GIS' }),
        frame('done', {
          session_id: 'a',
          references: [],
          no_relevant_info: false,
          degraded: [],
        }),
      ),
    )

    const received: ChatSseFrame[] = []

    await protectedStreamRequest(
      '/api/chat/stream',
      options,
      item => received.push(item),
    )

    expect(received.map(item => item.event))
      .toEqual(['meta', 'delta', 'done'])

    const request = fetchMock.mock.calls[0][1]

    expect(request?.credentials).toBe('same-origin')
    expect(request?.method).toBe('POST')

    const headers = new Headers(request?.headers)

    expect(headers.get('Accept')).toBe('text/event-stream')
    expect(headers.get('Content-Type')).toBe('application/json')
  })

  it('rejects requests from guests before fetch', async () => {
    status.value = 'guest'

    await expect(
      protectedStreamRequest(
        '/api/chat/stream',
        options,
        vi.fn(),
      ),
    ).rejects.toMatchObject({
      kind: 'business',
    })

    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('invalidates authentication on current HTTP 401', async () => {
    fetchMock.mockResolvedValue(httpError(401))

    await expect(
      protectedStreamRequest(
        '/api/chat/stream',
        options,
        vi.fn(),
      ),
    ).rejects.toMatchObject({
      status: 401,
      kind: 'http',
    })

    expect(invalidate).toHaveBeenCalledExactlyOnceWith(1)
  })

  it.each([403, 410, 429, 503])(
    'preserves HTTP %s without invalidating authentication',
    async (code) => {
      fetchMock.mockResolvedValue(httpError(code))

      await expect(
        protectedStreamRequest(
          '/api/chat/stream',
          options,
          vi.fn(),
        ),
      ).rejects.toMatchObject({
        status: code,
        kind: 'http',
      })

      expect(invalidate).not.toHaveBeenCalled()
    },
  )

  it('rejects a non-SSE successful response', async () => {
    fetchMock.mockResolvedValue(
      new Response('{}', {
        status: 200,
        headers: {
          'Content-Type': 'application/json',
        },
      }),
    )

    await expect(
      protectedStreamRequest(
        '/api/chat/stream',
        options,
        vi.fn(),
      ),
    ).rejects.toMatchObject({
      kind: 'protocol',
    })
  })

  it('maps malformed SSE frames to protocol errors', async () => {
    fetchMock.mockResolvedValue(
      sseResponse('event: delta\ndata: invalid\n\n'),
    )

    await expect(
      protectedStreamRequest(
        '/api/chat/stream',
        options,
        vi.fn(),
      ),
    ).rejects.toMatchObject({
      kind: 'protocol',
    })
  })

  it('does not deliver buffered frames after caller cancellation', async () => {
    const abort = new AbortController()

    fetchMock.mockResolvedValue(
      sseResponse(
        frame('delta', { text: 'first' }) +
        frame('delta', { text: 'late' }),
      ),
    )

    const received: ChatSseFrame[] = []

    await expect(
      protectedStreamRequest(
        '/api/chat/stream',
        {
          ...options,
          signal: abort.signal,
        },
        item => {
          received.push(item)
          abort.abort()
        },
      ),
    ).rejects.toMatchObject({
      name: 'AbortError',
    })

    expect(received).toHaveLength(1)

    expect(
      fetchMock.mock.calls[0][1]?.signal?.aborted,
    ).toBe(true)
  })

  it('stops delivering frames when the account changes', async () => {
    fetchMock.mockResolvedValue(
      sseResponse(
        frame('delta', { text: 'account A' }) +
        frame('delta', { text: 'late account A' }),
      ),
    )

    const received: ChatSseFrame[] = []

    await expect(
      protectedStreamRequest(
        '/api/chat/stream',
        options,
        item => {
          received.push(item)
          authRound.value += 1
        },
      ),
    ).rejects.toMatchObject({
      name: 'AbortError',
    })

    expect(received).toHaveLength(1)
    expect(invalidate).not.toHaveBeenCalled()
  })

  it('stops delivering frames on logout', async () => {
    fetchMock.mockResolvedValue(
      sseResponse(
        frame('delta', { text: 'first' }) +
        frame('delta', { text: 'late' }),
      ),
    )

    const received = vi.fn(() => {
      status.value = 'guest'
    })

    await expect(
      protectedStreamRequest(
        '/api/chat/stream',
        options,
        received,
      ),
    ).rejects.toMatchObject({
      name: 'AbortError',
    })

    expect(received).toHaveBeenCalledTimes(1)
  })

  it('ignores a late HTTP 401 from a previous account', async () => {
    let resolve!: (response: Response) => void

    fetchMock.mockReturnValue(
      new Promise<Response>(r => {
        resolve = r
      }),
    )

    const pending = protectedStreamRequest(
      '/api/chat/stream',
      options,
      vi.fn(),
    )

    const assertion = expect(pending).rejects.toMatchObject({
      name: 'AbortError',
    })

    authRound.value += 1

    resolve(httpError(401))

    await assertion

    expect(invalidate).not.toHaveBeenCalled()
  })

  it('maps fetch failures to network errors', async () => {
    fetchMock.mockRejectedValue(new TypeError('Network failed'))

    await expect(
      protectedStreamRequest(
        '/api/chat/stream',
        options,
        vi.fn(),
      ),
    ).rejects.toMatchObject({
      kind: 'network',
    })
  })

  it('times out while waiting for further stream data', async () => {
    vi.useFakeTimers()

    fetchMock.mockResolvedValue(
      new Response(
        new ReadableStream<Uint8Array>(),
        {
          headers: {
            'Content-Type': 'text/event-stream',
          },
        },
      ),
    )

    const pending = protectedStreamRequest(
      '/api/chat/stream',
      {
        ...options,
        timeoutMs: 100,
      },
      vi.fn(),
    )

    const assertion = expect(pending).rejects.toMatchObject({
      kind: 'timeout',
    })

    await vi.advanceTimersByTimeAsync(100)

    await assertion
  })
})
