const LOCAL_PART = /^[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+(?:\.[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+)*$/
const ALLOWED_DOMAINS = new Set(['stu.pku.edu.cn', 'pku.edu.cn'])

/** Trim, lowercase, then accept only the two exact PKU domains. */
export function normalizeCampusEmail(raw: string): string | null {
  const email = raw.trim().toLowerCase()
  if (!email || email.length > 254 || /[\u0000-\u001F\u007F\s<>]/.test(email)) return null
  const at = email.indexOf('@')
  if (at <= 0 || at !== email.lastIndexOf('@')) return null
  const local = email.slice(0, at)
  const domain = email.slice(at + 1)
  if (local.length > 64 || !LOCAL_PART.test(local) || !ALLOWED_DOMAINS.has(domain)) return null
  return email
}

export function maskCampusEmail(email: string): string {
  const [local = '', domain = ''] = email.split('@')
  return `${local.slice(0, 1)}***@${domain}`
}
