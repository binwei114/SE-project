import { describe, expect, it } from 'vitest'
import {
  normalizeChatInteraction,
  formatSelectedReply,
} from '../../src/api/chatInteraction'

describe('P4-12-C interaction normalization', () => {
  it('provides defaults for legacy responses', () => {
    expect(normalizeChatInteraction({})).toEqual({
      suggested_replies: [],
      reply_selection_mode: 'single',
      no_relevant_info: false,
    })
  })

  it.each([
    undefined,
    null,
    'invalid',
    123,
  ])('handles invalid response values: %s', input => {
    expect(normalizeChatInteraction(input)).toEqual({
      suggested_replies: [],
      reply_selection_mode: 'single',
      no_relevant_info: false,
    })
  })

  it('preserves valid single-choice options', () => {
    const options = [
      '想先了解具体研究问题',
      '看看这个方向的导师',
      '换个方向',
    ]

    expect(normalizeChatInteraction({
      suggested_replies: options,
      reply_selection_mode: 'single',
    })).toEqual({
      suggested_replies: options,
      reply_selection_mode: 'single',
      no_relevant_info: false,
    })
  })

  it('preserves valid multiple-choice options', () => {
    const options = [
      '编程实现一个功能',
      '理解数学原理',
      '分析数据或实验现象',
    ]

    expect(normalizeChatInteraction({
      suggested_replies: options,
      reply_selection_mode: 'multiple',
    })).toEqual({
      suggested_replies: options,
      reply_selection_mode: 'multiple',
      no_relevant_info: false,
    })
  })

  it('defaults a missing mode to single choice', () => {
    expect(normalizeChatInteraction({
      suggested_replies: ['继续了解'],
    })).toEqual({
      suggested_replies: ['继续了解'],
      reply_selection_mode: 'single',
      no_relevant_info: false,
    })
  })

  it.each([
    null,
    '',
    'unknown',
    'multi',
    1,
    true,
  ])('discards options with invalid mode: %s', mode => {
    expect(normalizeChatInteraction({
      suggested_replies: ['继续了解'],
      reply_selection_mode: mode,
      no_relevant_info: true,
    })).toEqual({
      suggested_replies: [],
      reply_selection_mode: 'single',
      no_relevant_info: true,
    })
  })

  it('rejects the entire option group containing invalid entries', () => {
    expect(normalizeChatInteraction({
      suggested_replies: [
        ' 人工智能 ',
        '',
        null,
        12,
        '地理信息科学',
        '人工智能',
        '   ',
        '数据科学',
      ],
      reply_selection_mode: 'multiple',
    }).suggested_replies).toEqual([])
  })

  it('trims and deduplicates a fully valid group in display order', () => {
    expect(normalizeChatInteraction({
      suggested_replies: [' 人工智能 ', '人工智能', ' 地理信息科学 ', '数据科学'],
      reply_selection_mode: 'multiple',
    })).toEqual({
      suggested_replies: ['人工智能', '地理信息科学', '数据科学'],
      reply_selection_mode: 'multiple',
      no_relevant_info: false,
    })
  })

  it.each([['   '], [123], [null]])('rejects invalid option %s but retains valid mode and retrieval flag', (invalid) => {
    expect(normalizeChatInteraction({
      suggested_replies: ['继续了解', invalid],
      reply_selection_mode: 'multiple',
      no_relevant_info: true,
    })).toEqual({
      suggested_replies: [],
      reply_selection_mode: 'multiple',
      no_relevant_info: true,
    })
  })

  it.each([
    null,
    '继续了解',
    12,
    {},
  ])('discards non-array options: %s', value => {
    expect(normalizeChatInteraction({
      suggested_replies: value,
      reply_selection_mode: 'single',
    }).suggested_replies).toEqual([])
  })

  it('supports a single valid option', () => {
    expect(normalizeChatInteraction({
      suggested_replies: ['继续了解'],
      reply_selection_mode: 'single',
    }).suggested_replies).toEqual(['继续了解'])
  })

  it('does not truncate five valid options', () => {
    const options = ['A', 'B', 'C', 'D', 'E']

    expect(normalizeChatInteraction({
      suggested_replies: options,
      reply_selection_mode: 'multiple',
    }).suggested_replies).toEqual(options)
  })

  it('does not mutate the original response array', () => {
    const options = [' A ', 'B', 'A']

    const result = normalizeChatInteraction({
      suggested_replies: options,
    })

    result.suggested_replies.push('C')

    expect(options).toEqual([' A ', 'B', 'A'])
  })

  it('preserves an explicit no-result status', () => {
    expect(normalizeChatInteraction({
      no_relevant_info: true,
    }).no_relevant_info).toBe(true)
  })

  it.each([
    false,
    undefined,
    null,
    'true',
    1,
  ])('does not infer no-result status from %s', value => {
    expect(normalizeChatInteraction({
      no_relevant_info: value,
    }).no_relevant_info).toBe(false)
  })
})

describe('P4-12-C confirmed reply formatting', () => {
  const options = [
    '编程实现一个功能',
    '理解数学原理',
    '分析数据或实验现象',
  ]

  it('sends single-choice text without a prefix', () => {
    expect(formatSelectedReply(
      options,
      [options[1]],
      'single',
    )).toBe('理解数学原理')
  })

  it('formats multiple choices in display order', () => {
    expect(formatSelectedReply(
      options,
      [options[2], options[0]],
      'multiple',
    )).toBe(
      '我选择：编程实现一个功能；分析数据或实验现象',
    )
  })

  it('supports one selected item in multiple mode', () => {
    expect(formatSelectedReply(
      options,
      [options[1]],
      'multiple',
    )).toBe('我选择：理解数学原理')
  })

  it('deduplicates repeated selected values', () => {
    expect(formatSelectedReply(
      options,
      [options[2], options[0], options[2]],
      'multiple',
    )).toBe(
      '我选择：编程实现一个功能；分析数据或实验现象',
    )
  })

  it.each(['single', 'multiple'] as const)(
    'rejects empty selections in %s mode',
    mode => {
      expect(formatSelectedReply(
        options,
        [],
        mode,
      )).toBeUndefined()
    },
  )

  it.each(['single', 'multiple'] as const)(
    'rejects stale or unknown values in %s mode',
    mode => {
      expect(formatSelectedReply(
        options,
        [options[0], '旧问题选项'],
        mode,
      )).toBeUndefined()
    },
  )

  it('rejects multiple selected values in single mode', () => {
    expect(formatSelectedReply(
      options,
      [options[0], options[1]],
      'single',
    )).toBeUndefined()
  })
})
