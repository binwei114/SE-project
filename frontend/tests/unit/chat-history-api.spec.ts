import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('../../src/auth/protectedRequest', () => ({
  protectedRequest: vi.fn(),
}))

import { protectedRequest } from '../../src/auth/protectedRequest'
import {
  requestChatHistoryPage,
  requestAllChatHistory,
  type ChatHistoryDetail,
  type HistoryMessage,
} from '../../src/api/chatHistory'

const requestMock = vi.mocked(protectedRequest)

function message(id: number): HistoryMessage {
  return {
    id,
    role: id % 2 === 0 ? 'assistant' : 'user',
    content: `message ${id}`,
    citations: [],
    created_at: '2026-11-28T01:00:00Z',
  }
}

function detail(
  page: number,
  items: HistoryMessage[],
  total: number,
): ChatHistoryDetail {
  return {
    session_id: 'session-a',
    created_at: '2026-11-28T01:00:00Z',
    last_active_at: '2026-11-28T01:00:00Z',
    expires_at: '2026-12-05T01:00:00Z',
    items,
    total,
    page,
    page_size: 100,
  }
}

describe('P4-11 chat history API', () => {
  beforeEach(() => {
    requestMock.mockReset()
  })

  it('uses the protected GET endpoint and pagination', async () => {
    const controller = new AbortController()

    requestMock.mockResolvedValueOnce(detail(1, [], 0))

    await requestChatHistoryPage(
      'session-a',
      1,
      100,
      controller.signal,
    )

    expect(requestMock).toHaveBeenCalledWith(
      '/api/chat/sessions/session-a?page=1&page_size=100',
      {
        method: 'GET',
        signal: controller.signal,
      },
    )
  })

  it('restores an empty history', async () => {
    requestMock.mockResolvedValueOnce(detail(1, [], 0))

    const result = await requestAllChatHistory(
      'session-a',
      new AbortController().signal,
    )

    expect(result).toEqual([])
    expect(requestMock).toHaveBeenCalledTimes(1)
  })

  it('loads all history pages in message order', async () => {
    const firstPage = Array.from(
      { length: 100 },
      (_, index) => message(index + 1),
    )

    requestMock
      .mockResolvedValueOnce(detail(1, firstPage, 102))
      .mockResolvedValueOnce(detail(2, [
        message(101),
        message(102),
      ], 102))

    const result = await requestAllChatHistory(
      'session-a',
      new AbortController().signal,
    )

    expect(result).toHaveLength(102)
    expect(result[0]?.id).toBe(1)
    expect(result.at(-1)?.id).toBe(102)
    expect(requestMock).toHaveBeenCalledTimes(2)
  })

  it('rejects a mismatched session response', async () => {
    requestMock.mockResolvedValueOnce({
      ...detail(1, [], 0),
      session_id: 'session-b',
    })

    await expect(requestAllChatHistory(
      'session-a',
      new AbortController().signal,
    )).rejects.toThrow('历史对话返回格式异常')
  })

  it('rejects duplicated or unordered message IDs', async () => {
    requestMock.mockResolvedValueOnce(detail(
      1,
      [message(2), message(1)],
      2,
    ))

    await expect(requestAllChatHistory(
      'session-a',
      new AbortController().signal,
    )).rejects.toThrow('历史消息格式或顺序异常')
  })

  it('rejects incomplete history pages', async () => {
    requestMock.mockResolvedValueOnce(
      detail(1, [message(1)], 102),
    )

    await expect(requestAllChatHistory(
      'session-a',
      new AbortController().signal,
    )).rejects.toThrow('历史消息读取不完整')
  })

  it('does not read a cancelled request', async () => {
    const controller = new AbortController()
    controller.abort()

    await expect(requestAllChatHistory(
      'session-a',
      controller.signal,
    )).rejects.toMatchObject({ name: 'AbortError' })

    expect(requestMock).not.toHaveBeenCalled()
  })

  it('discards a response received after cancellation', async () => {
    const controller = new AbortController()

    requestMock.mockImplementationOnce(async () => {
      controller.abort()
      return detail(1, [message(1)], 1)
    })

    await expect(requestAllChatHistory(
      'session-a',
      controller.signal,
    )).rejects.toMatchObject({ name: 'AbortError' })
  })
})

describe('P4-12-C paginated interaction history', () => {
  beforeEach(() => {
    requestMock.mockReset()
  })

  it('provides defaults for legacy history rows', async () => {
    requestMock.mockResolvedValueOnce(detail(
      1,
      [message(1), message(2)],
      2,
    ))

    const result = await requestAllChatHistory(
      'session-a',
      new AbortController().signal,
    )

    expect(result).toHaveLength(2)

    for (const row of result) {
      expect(row.suggested_replies).toEqual([])
      expect(row.reply_selection_mode).toBe('single')
      expect(row.no_relevant_info).toBe(false)
    }
  })

  it('restores interaction fields across three pages', async () => {
    const firstPage = Array.from(
      { length: 100 },
      (_, index) => message(index + 1),
    )

    const secondPage = Array.from(
      { length: 100 },
      (_, index) => message(index + 101),
    )

    const earlierQuestion = {
      ...message(100),
      role: 'assistant' as const,
      suggested_replies: ['继续了解', '换个方向'],
      reply_selection_mode: 'single' as const,
      no_relevant_info: false,
    }

    const laterQuestion = {
      ...message(200),
      role: 'assistant' as const,
      suggested_replies: ['补充条件', '重新寻找'],
      reply_selection_mode: 'single' as const,
      no_relevant_info: true,
    }

    const lastQuestion = {
      ...message(202),
      role: 'assistant' as const,
      content: '哪些体验让你更想继续探索？',
      suggested_replies: [
        '编程实现一个功能',
        '分析数据或实验现象',
      ],
      reply_selection_mode: 'multiple' as const,
      no_relevant_info: false,
    }

    requestMock
      .mockResolvedValueOnce(detail(
        1,
        [...firstPage.slice(0, 99), earlierQuestion],
        202,
      ))
      .mockResolvedValueOnce(detail(
        2,
        [...secondPage.slice(0, 99), laterQuestion],
        202,
      ))
      .mockResolvedValueOnce(detail(
        3,
        [message(201), lastQuestion],
        202,
      ))

    const result = await requestAllChatHistory(
      'session-a',
      new AbortController().signal,
    )

    expect(result).toHaveLength(202)

    expect(result.map(row => row.id)).toEqual(
      Array.from({ length: 202 }, (_, index) => index + 1),
    )

    expect(result[99]).toMatchObject({
      suggested_replies: ['继续了解', '换个方向'],
      reply_selection_mode: 'single',
      no_relevant_info: false,
    })

    expect(result[199]).toMatchObject({
      suggested_replies: ['补充条件', '重新寻找'],
      no_relevant_info: true,
    })

    expect(result[201]).toMatchObject({
      content: '哪些体验让你更想继续探索？',
      suggested_replies: [
        '编程实现一个功能',
        '分析数据或实验现象',
      ],
      reply_selection_mode: 'multiple',
      no_relevant_info: false,
    })

    expect(requestMock).toHaveBeenCalledTimes(3)
  })

  it('preserves content and rejects invalid or user-side options', async () => {
    requestMock.mockResolvedValueOnce({
      ...detail(1, [], 2),
      items: [
        {
          ...message(1),
          role: 'user',
          content: '用户问题',
          suggested_replies: ['不应显示的选项'],
          reply_selection_mode: 'multiple',
          no_relevant_info: true,
        },
        {
          ...message(2),
          role: 'assistant',
          content: '仍然有效的回答正文',
          suggested_replies: ['继续了解'],
          reply_selection_mode: 'invalid',
        },
      ],
    })

    const result = await requestAllChatHistory(
      'session-a',
      new AbortController().signal,
    )

    expect(result[0]).toMatchObject({
      content: '用户问题',
      suggested_replies: [],
      reply_selection_mode: 'single',
      no_relevant_info: false,
    })

    expect(result[1]).toMatchObject({
      content: '仍然有效的回答正文',
      suggested_replies: [],
      reply_selection_mode: 'single',
    })
  })
})
