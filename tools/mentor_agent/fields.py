"""把条目页抽取结果落到按人记录上，并补齐电话与办公室。"""

from __future__ import annotations

import re
from typing import Any, Dict, List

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
          fill_only: bool = False) -> None:
    title = _clean(fields.get('title'))
    if title and not (fill_only and _has(result, 'title')):
        result['title'] = {'value': title, 'evidence': _norm_proofs(proofs.get('title') or [])}

    directions = [d for d in (fields.get('research_directions') or []) if _clean(d)]
    if directions and not (fill_only and _has(result, 'research_directions')):
        result['research_directions'] = {
            'values': directions,
            'evidence': _norm_proofs(proofs.get('research_directions') or []),
        }

    description = _clean(fields.get('description'))
    if description and not (fill_only and _has(result, 'description')):
        result['description'] = {'value': description,
                                 'evidence': _norm_proofs(proofs.get('description') or [])}

    email = _clean(fields.get('email'))
    if email and '@' in email and not (fill_only and _has(result, 'email')):
        result['email'] = {'value': email, 'status': 'needs_review',
                           'evidence': _norm_proofs(proofs.get('email') or [])}


def contacts(result: Dict[str, Any], text: str, url: str, collected_at: str) -> None:
    for field, pattern in (('phone', PHONE), ('office', OFFICE)):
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
