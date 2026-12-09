import { describe, expect, it } from 'vitest'

import {
  normalizeSessionTitle,
  sessionTitleFromMessages,
  normalizeHistoryTitle,
} from '../../src/utils/sessionTitle'

describe('Issue #131 session title rules', () => {
  it.each([
    ['你是谁', '你是谁'],
    ['人工智能方向有哪些导师', '人工智能方向有哪些导师'],
    ['  人工智能\n\t研究方向  ', '人工智能 研究方向'],
    ['AI 🤖 研究方向', 'AI 🤖 研究方向'],
    ['123', '123'],
    ['。！？……', ''],
    ['😀🎉', ''],
    [' \t\n ', ''],
    ['---++￥', ''],
    ['', ''],
  ])('normalizes %j to %j', (input, expected) => {
    expect(normalizeSessionTitle(input)).toBe(expected)
  })

  it('keeps exactly 30 code points without ellipsis', () => {
    const text = '研'.repeat(30)

    expect(normalizeSessionTitle(text)).toBe(text)
  })

  it('truncates longer titles to 30 code points and ellipsis', () => {
    const text = '研'.repeat(31)

    expect(normalizeSessionTitle(text))
      .toBe('研'.repeat(30) + '…')
  })

  it('does not split an emoji surrogate pair', () => {
    const text = '中'.repeat(29) + '😀' + '文'

    const result = normalizeSessionTitle(text)

    expect(result).toBe('中'.repeat(29) + '😀…')
    expect(Array.from(result)).toHaveLength(31)
  })

  it('recognizes supplementary-plane CJK characters', () => {
    expect(normalizeSessionTitle('𠮷')).toBe('𠮷')
  })

  it('rejects non-string input safely', () => {
    for (const value of [undefined, null, 123, {}]) {
      expect(normalizeSessionTitle(value)).toBe('')
    }
  })

  it('finds the first valid user question', () => {
    expect(sessionTitleFromMessages([
      { role: 'user', content: '。' },
      { role: 'assistant', content: '请补充您的问题' },
      { role: 'user', content: '😀🎉' },
      { role: 'user', content: ' \n\t ' },
      { role: 'user', content: '计算机视觉' },
      { role: 'assistant', content: '知识库中暂无相关信息' },
      { role: 'user', content: '还有呢' },
    ])).toBe('计算机视觉')
  })

  it('returns an empty title without a valid user question', () => {
    expect(sessionTitleFromMessages([])).toBe('')

    expect(sessionTitleFromMessages([
      { role: 'user', content: '。' },
      { role: 'assistant', content: '有效的助手回答' },
    ])).toBe('')
  })

  it('preserves the first question after continuation', () => {
    const messages = [
      { role: 'user', content: '人工智能方向' },
      { role: 'assistant', content: '导师推荐' },
    ]

    const title = sessionTitleFromMessages(messages)

    messages.push(
      { role: 'user', content: '还有其他方向吗' },
      { role: 'assistant', content: '知识库中暂无相关信息' },
    )

    expect(sessionTitleFromMessages(messages)).toBe(title)
  })

  it('accepts missing and malformed server titles', () => {
    for (const value of [undefined, null, 123, {}, '']) {
      expect(normalizeHistoryTitle(value)).toBe('')
    }
  })

  it('preserves already truncated server titles', () => {
    const title = '中'.repeat(29) + '😀…'

    expect(normalizeHistoryTitle(title)).toBe(title)
  })

  it('preserves a valid server title with a symbolic prefix', () => {
    const title = '😀'.repeat(30) + '…'

    expect(normalizeHistoryTitle(title)).toBe(title)
  })
})
