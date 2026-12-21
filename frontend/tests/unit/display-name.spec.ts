import { describe, expect, test } from 'vitest'

import {
  DISPLAY_NAME_MAX_CODE_POINTS,
  DISPLAY_NAME_MESSAGES,
  validateDisplayName,
} from '../../src/auth/displayName'

describe('#147 display name validation', () => {
  test('trims spaces and accepts Chinese, English, numbers and common punctuation', () => {
    expect(validateDisplayName(' 张三 ')).toEqual({ ok: true, value: '张三' })
    expect(validateDisplayName('Alice 2024')).toEqual({ ok: true, value: 'Alice 2024' })
    expect(validateDisplayName('张三-测试_01')).toEqual({ ok: true, value: '张三-测试_01' })
    expect(validateDisplayName('AI 助理！')).toEqual({ ok: true, value: 'AI 助理！' })
    expect(validateDisplayName('A.B,C: D?')).toEqual({ ok: true, value: 'A.B,C: D?' })
  })

  test('counts Unicode code points, not UTF-16 code units', () => {
    expect(DISPLAY_NAME_MAX_CODE_POINTS).toBe(20)
    expect(validateDisplayName('张'.repeat(20))).toEqual({ ok: true, value: '张'.repeat(20) })
    expect(validateDisplayName('张'.repeat(21))).toEqual({
      ok: false,
      message: DISPLAY_NAME_MESSAGES.tooLong,
    })
    // 非 BMP 汉字按码点计 1，重复 20 次仍合法。
    expect(validateDisplayName('𠮷'.repeat(20))).toEqual({
      ok: true,
      value: '𠮷'.repeat(20),
    })
  })

  test.each(['', '   ', '\u3000'])('rejects an empty name %j', raw => {
    expect(validateDisplayName(raw)).toEqual({
      ok: false,
      message: DISPLAY_NAME_MESSAGES.empty,
    })
  })

  test.each(['张\n三', '张\t三', '\n张三', '张三\x00', '张三\u200b'])(
    'rejects control characters or line breaks %j',
    raw => {
      expect(validateDisplayName(raw)).toEqual({
        ok: false,
        message: DISPLAY_NAME_MESSAGES.control,
      })
    },
  )

  test.each(['😀', '张三😀', '𐐷'])('rejects unsupported characters %j', raw => {
    expect(validateDisplayName(raw)).toEqual({
      ok: false,
      message: DISPLAY_NAME_MESSAGES.chars,
    })
  })

  test('accepts HTML-looking names for plain-text rendering', () => {
    expect(validateDisplayName('<b>张三</b>')).toEqual({
      ok: true,
      value: '<b>张三</b>',
    })
  })
})
