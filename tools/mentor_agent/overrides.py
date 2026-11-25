"""人工复核结论：独立文件、优先级最高、重跑不覆盖。

人工补的内容必须自带来源地址，否则和机器猜的没有区别。文件放在
`<批次>/manual_overrides/<学院>__<姓名>.json`：

    {
      "sample_id": "computer/曹东刚",
      "reviewer": "组员姓名",
      "reviewed_at": "2026-11-19",
      "source_url": "https://caodg.github.io/caodg/",
      "note": "以本人主页为准",
      "fields": {"email": "caodg@pku.edu.cn", "homepage_url": "https://caodg.github.io/caodg/"}
    }

`fields` 里的 `null` 表示人工确认该项不存在，会清空机器结果并记为 `not_provided`。
重跑时若机器结果相对上次应用人工结论时发生变化，记录 `override_stale` 并在报告里提示复核。
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import result as result_mod

FIELDS = ('title', 'research_directions', 'description', 'email', 'phone', 'office', 'homepage_url')


def path_for(directory, sample_id: str) -> Path:
    return Path(directory) / (result_mod.slug(sample_id) + '.json')


def load(directory, sample_id: str) -> Optional[Dict[str, Any]]:
    path = path_for(directory, sample_id)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def fingerprint(person: Dict[str, Any]) -> str:
    basis = {
        'title': person['title']['value'],
        'dirs': person['research_directions']['values'],
        'email': person['email']['value'],
        'phone': person['phone']['value'],
        'homepage': person['homepage']['url'],
        'papers': len(person['papers_from_homepage']),
    }
    return hashlib.sha256(json.dumps(basis, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]


def apply(person: Dict[str, Any], override: Dict[str, Any]) -> List[str]:
    """把人工结论写进记录；返回被覆盖的字段名。缺来源地址时整份忽略并记失败。"""
    fields = override.get('fields') or {}
    if not fields:
        return []
    source = override.get('source_url')
    if not source:
        result_mod.failure(person, None, 'override_missing_source')
        return []

    evidence = {
        'url': source,
        'snippet': '人工复核录入' + ('：' + override['note'] if override.get('note') else ''),
        'method': 'manual',
        'reviewer': override.get('reviewer'),
        'reviewed_at': override.get('reviewed_at'),
    }
    applied = []
    for field in FIELDS:
        if field not in fields:
            continue
        value = fields[field]
        if field == 'homepage_url':
            person['homepage'] = ({'url': value, 'basis': 'manual', 'tier': 'manual',
                                   'evidence': [evidence]} if value
                                  else {'url': None, 'basis': None, 'tier': None, 'evidence': []})
        elif field == 'research_directions':
            values = [v for v in (value or []) if v]
            person['research_directions'] = {'values': values,
                                             'evidence': [evidence] if values else []}
        elif field in ('email', 'phone', 'office'):
            person[field] = {'value': value, 'status': 'reviewed' if value else 'not_provided',
                             'evidence': [evidence] if value else []}
        else:
            person[field] = {'value': value, 'evidence': [evidence] if value else []}
        applied.append(field)

    person['status'] = 'done'
    person['override'] = {
        'reviewer': override.get('reviewer'),
        'reviewed_at': override.get('reviewed_at'),
        'source_url': source,
        'fields': applied,
    }
    return applied


def attach(person: Dict[str, Any], directory, state: Optional[Dict[str, str]] = None,
           *, key: Optional[str] = None) -> List[str]:
    """应用人工结论；`state` 保存上次应用时的机器指纹，用于提示机器结果已变化。"""
    key = key or person['sample_id']
    override = load(directory, key)
    if override is None and person.get('raw_sample_id'):
        override = load(directory, person['raw_sample_id'])
    if override is None:
        return []
    before = fingerprint(person)
    if state is not None and key in state and state[key] != before:
        person['override_stale'] = True
    applied = apply(person, override)
    if applied and state is not None:
        state[key] = before
    return applied
