import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('../../src/auth/protectedRequest', () => ({
  protectedRequest: vi.fn(),
}))

import { protectedRequest } from '../../src/auth/protectedRequest'

import {
  requestChatSessions,
  type ChatSessionList,
  type ChatSessionSummary,
} from '../../src/api/chatHistory'

const requestMock = vi.mocked(protectedRequest)

const session: ChatSessionSummary = {
  session_id: 'session-a',
  created_at: '2026-11-29T01:00:00Z',
  last_active_at: '2026-11-29T01:05:00Z',
  expires_at: '2026-12-06T01:05:00Z',
  message_count: 2,
  title: '',
  last_message: '已保存的对话摘要',
}

function list(
  items: ChatSessionSummary[],
  page = 1,
  total = items.length,
): ChatSessionList {
  return {
    items,
    total,
    page,
    page_size: 20,
  }
}

describe('P4-11 history list API', () => {
  beforeEach(() => {
    requestMock.mockReset()
  })

  it('requests the authenticated history list', async () => {
    const controller = new AbortController()

    requestMock.mockResolvedValueOnce(list([session]))

    expect(await requestChatSessions(
      1,
      20,
      controller.signal,
    )).toEqual(list([session]))

    expect(requestMock).toHaveBeenCalledWith(
      '/api/chat/sessions?page=1&page_size=20',
      {
        method: 'GET',
        signal: controller.signal,
      },
    )
  })

  it('accepts an empty session list', async () => {
    requestMock.mockResolvedValueOnce(list([]))

    expect(await requestChatSessions()).toEqual(list([]))
  })

  it('preserves server order and pagination metadata', async () => {
    const items = [
      session,
      {
        ...session,
        session_id: 'session-b',
        last_active_at: '2026-11-28T01:00:00Z',
      },
    ]

    requestMock.mockResolvedValueOnce(list(items, 2, 22))

    const result = await requestChatSessions(2)

    expect(result.items).toEqual(items)
    expect(result.total).toBe(22)
    expect(result.page).toBe(2)
  })

  it('rejects incorrect pagination metadata', async () => {
    requestMock.mockResolvedValueOnce(list([], 2))

    await expect(
      requestChatSessions(1),
    ).rejects.toThrow('历史列表返回格式异常')
  })

  it('rejects an invalid message preview', async () => {
    requestMock.mockResolvedValueOnce({
      ...list([session]),
      items: [{
        ...session,
        last_message: null,
      }],
    })

    await expect(
      requestChatSessions(),
    ).rejects.toThrow('历史会话摘要格式异常')
  })

  it('discards a cancelled list response', async () => {
    const controller = new AbortController()

    requestMock.mockImplementationOnce(async () => {
      controller.abort()
      return list([session])
    })

    await expect(requestChatSessions(
      1,
      20,
      controller.signal,
    )).rejects.toMatchObject({ name: 'AbortError' })
  })
})

describe('Issue #131 history title compatibility', () => {
  beforeEach(() => {
    requestMock.mockReset()
  })

  it('preserves the server title and last message independently', async () => {
    const item = {
      ...session,
      title: '人工智能方向有哪些导师',
      last_message: '知识库中暂无相关信息',
    }

    requestMock.mockResolvedValueOnce(list([item]))

    const result = await requestChatSessions()

    expect(result.items[0]).toEqual(item)
    expect(requestMock).toHaveBeenCalledTimes(1)
  })

  it('accepts legacy responses without title', async () => {
    const legacy = { ...session }

    delete legacy.title

    requestMock.mockResolvedValueOnce(list([legacy]))

    const result = await requestChatSessions()

    expect(result.items[0]?.title).toBe('')
    expect(result.items[0]?.last_message)
      .toBe(legacy.last_message)

    expect(requestMock).toHaveBeenCalledTimes(1)
  })

  it.each([null, 123, {}, []])(
    'normalizes malformed title %j without rejecting the list',
    async value => {
      requestMock.mockResolvedValueOnce({
        ...list([session]),
        items: [{
          ...session,
          title: value,
        }],
      })

      const result = await requestChatSessions()

      expect(result.items[0]?.title).toBe('')
      expect(result.items[0]?.last_message)
        .toBe(session.last_message)
    },
  )
})
