/** 显示名校验：与后端 `normalize_display_name` 保持同一规则。 */

export const DISPLAY_NAME_MAX_CODE_POINTS = 20

export const DISPLAY_NAME_MESSAGES = {
  empty: '显示名不能为空',
  tooLong: '显示名不能超过 20 个字符',
  control: '显示名不能包含控制字符或换行',
  chars: '显示名包含不支持的字符',
} as const

export type DisplayNameValidation =
  | { ok: true; value: string }
  | { ok: false; message: string }

// 控制字符、格式字符、代理项与行/段分隔符（含换行、制表符、零宽字符）。
const CONTROL_OR_LINEBREAK = /[\p{Cc}\p{Cf}\p{Cs}\p{Zl}\p{Zp}]/u

// 允许中英文（拉丁字母与 CJK 汉字）、数字、组合标记、标点、空格，以及常用 ASCII 标点/符号。
const ALLOWED_DISPLAY_NAME = /^[\p{Script=Latin}\p{Script=Han}\p{Nd}\p{M}\p{P}\p{Zs}\x21-\x7E]*$/u

export function validateDisplayName(raw: string): DisplayNameValidation {
  if (CONTROL_OR_LINEBREAK.test(raw)) {
    return { ok: false, message: DISPLAY_NAME_MESSAGES.control }
  }

  const value = raw.trim()
  if (!value) {
    return { ok: false, message: DISPLAY_NAME_MESSAGES.empty }
  }
  if (Array.from(value).length > DISPLAY_NAME_MAX_CODE_POINTS) {
    return { ok: false, message: DISPLAY_NAME_MESSAGES.tooLong }
  }
  if (!ALLOWED_DISPLAY_NAME.test(value)) {
    return { ok: false, message: DISPLAY_NAME_MESSAGES.chars }
  }

  return { ok: true, value }
}
