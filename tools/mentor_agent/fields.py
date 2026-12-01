"""把条目页抽取结果落到按人记录上，并补齐电话与办公室。"""

from __future__ import annotations

import re
from typing import Any, Dict, List

# 页脚常见的管理员信箱，绝不能被当成教师本人的联系方式。
GENERIC_MAILBOXES = frozenset((
    'webmaster', 'postmaster', 'admin', 'administrator', 'root', 'noreply', 'no-reply',
    'support', 'service', 'sysadmin', 'hostmaster', 'abuse', 'mailer-daemon',
))
AT = r'@|[ \t]*(?:\[at\]|\(at\)|\{at\})[ \t]*|[ \t]+at[ \t]+'
DOT = r'\.|[ \t]*(?:\[dot\]|\(dot\)|\{dot\})[ \t]*|[ \t]+dot[ \t]+'
DOMAIN_PART = r'[a-z0-9](?:[a-z0-9-]*[a-z0-9])?'
EMAIL = re.compile(
    rf'(?P<local>[a-z0-9_.+-]+)(?:{AT})(?P<domain>{DOMAIN_PART}'
    rf'(?:(?:{DOT}){DOMAIN_PART})*(?:{DOT})[a-z]{{2,}})(?![a-z0-9-]|(?:{DOT})[a-z0-9-])', re.I)
DOT_RE = re.compile(DOT, re.I)
LABEL = re.compile(r'(?:电子邮箱|电子邮件|邮箱|e-?mail)\s*[:：]?\s*$', re.I)


EMAIL_SPACED_PKU = re.compile(
    r'(?:电子邮箱|电子邮件|邮箱|e-?mail)\s*[:：]\s*([a-z0-9_.+-]+)[ \t]+((?:[a-z0-9-]+\.)*pku\.edu\.cn)\b',
    re.I,
)


def find_email(text: str):
    """挑一个"像是本人"的邮箱：先排除管理员信箱，再优先取标签后面的那个。"""
    if not text:
        return None, None
    fallback = (None, None)
    for match in EMAIL.finditer(text):
        if match['local'].lower() in GENERIC_MAILBOXES:
            continue
        email = match['local'] + '@' + DOT_RE.sub('.', match['domain'])
        candidate = (email, match.group())
        if LABEL.search(text[max(0, match.start() - 24):match.start()]):
            return candidate
        if fallback[0] is None:
            fallback = candidate
    if fallback[0] is None:
        spaced = EMAIL_SPACED_PKU.search(text)
        if spaced and spaced.group(1).lower() not in GENERIC_MAILBOXES:
            return f"{spaced.group(1)}@{spaced.group(2)}", spaced.group(0).strip()
    return fallback


PHONE = re.compile(r'(?:办公电话|联系电话|电话|Tel|Phone)\s*[：:]\s*([0-9+\-()（）转ext.\s]{6,40})', re.I)
OFFICE = re.compile(r'(?:办公室|办公地点|办公地址|Office)\s*[：:]\s*([^\n]{2,40})')
PLACEHOLDER = re.compile(r'^(暂无|无|未提供|待补充|N/?A|-|—)$', re.I)


def _clean(value: Any) -> Any:
    if isinstance(value, str):
        value = value.strip()
        if not value or PLACEHOLDER.match(value):
            return None
    return value


def _norm_proofs(items: List[Dict[str, Any]], method: str = 'rule') -> List[Dict[str, Any]]:
    return [dict(item, method=item.get('method', method)) for item in items]


def _has(result: Dict[str, Any], field: str) -> bool:
    value = result.get(field) or {}
    if 'value' in value:
        return bool(value.get('value'))
    return bool(value.get('values'))


def apply(result: Dict[str, Any], fields: Dict[str, Any], proofs: Dict[str, List[Dict[str, Any]]],
          fill_only: bool = False, text: str = None, url: str = None,
          collected_at: str = None) -> None:
    for field in ('title', 'major', 'employer_unit', 'description',
                  'research_directions', 'topics', 'academic_services', 'courses'):
        value = fields.get(field)
        key = 'values' if field in ('research_directions', 'topics', 'academic_services', 'courses') else 'value'
        value = [v for v in (_clean(v) for v in (value or [])) if v] if key == 'values' else _clean(value)
        if value and not (fill_only and _has(result, field)):
            result[field] = {key: value, 'evidence': _norm_proofs(proofs.get(field) or [])}

    picked, snippet = find_email(text) if text else (None, None)
    email = picked or _clean(fields.get('email'))
    if email and '@' in email and email.split('@')[0].lower() in GENERIC_MAILBOXES:
        email = None
    if email and not (fill_only and _has(result, 'email')):
        evidence = _norm_proofs(proofs.get('email') or [])
        if picked and url:
            base = next((item for item in evidence if item.get('snippet') == snippet), {})
            evidence = [dict(base, url=url, snippet=snippet,
                             collected_at=collected_at, method=base.get('method', 'rule'))]
        result['email'] = {'value': email, 'status': 'needs_review', 'evidence': evidence}


def contacts(result: Dict[str, Any], text: str, url: str, collected_at: str, *, fill_only=False) -> None:
    for field, pattern in (('phone', PHONE), ('office', OFFICE)):
        if fill_only and _has(result, field):
            continue
        match = pattern.search(text or '')
        if not match:
            continue
        value = _clean(match.group(1))
        if not value:
            continue
        result[field] = {
            'value': value,
            'status': 'needs_review',
            'evidence': [{'url': url, 'snippet': match.group(0).strip(),
                          'collected_at': collected_at, 'method': 'rule'}],
        }


def apply_title_hint(person):
    if not person.get('title_hint') or (_has(person, 'title') and person['title'].get('evidence')):
        return
    evidence = person.get('title_hint_evidence')
    if not evidence:
        directory = next((item for item in person.get('directories') or [] if item.get('url')), None)
        if directory:
            evidence = dict(directory, snippet=person.get('raw_name') or person['name'])
    if evidence and evidence.get('url'):
        person['title'] = {'value': person['title_hint'], 'evidence': _norm_proofs([evidence])}
