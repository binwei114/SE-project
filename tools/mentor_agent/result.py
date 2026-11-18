"""按人原子的补全结果记录：字段、证据、失败与轨迹。

每条记录单独落盘，批次目录只保存索引与报告，因此中断后可以只重跑未完成的人。
字段值为空表示"未提供/未查到"，与"抽取出空字符串"不是一回事；所有非空字段都必须
带来源证据，由 :func:`validate` 检查。
"""

from __future__ import annotations

import json
import os
import tempfile
from typing import Any, Dict, List, Optional

SCHEMA_VERSION = 1

# 需要证据的非空字段路径
EVIDENCED_FIELDS = (
    'title',
    'research_directions',
    'description',
    'homepage',
    'email',
    'phone',
    'office',
    'papers_from_homepage',
    'papers_from_index',
)


def evidence(url: str, snippet: str, method: str, **extra: Any) -> Dict[str, Any]:
    """构造一条字段证据。method 说明抽取方式：rule / search / model / manual。"""
    item = {'url': url, 'snippet': snippet, 'method': method}
    item.update({k: v for k, v in extra.items() if v is not None})
    return item


def new_person(sample: Dict[str, Any]) -> Dict[str, Any]:
    return {
        'schema_version': SCHEMA_VERSION,
        'sample_id': sample['sample_id'],
        'entrance_id': sample.get('entrance_id'),
        'name': sample['name'],
        'college_id': sample['college_id'],
        'unit': sample['unit'],
        'unit_role': sample.get('unit_role', 'employer'),
        'entry_url': (sample.get('entry_urls') or [None])[0],
        'status': 'pending',
        'gate': {'status': 'unknown', 'quote': None, 'source_url': None},
        'title': {'value': None, 'evidence': []},
        'research_directions': {'values': [], 'evidence': []},
        'description': {'value': None, 'evidence': []},
        'homepage': {'url': None, 'basis': None, 'tier': None, 'evidence': []},
        'homepage_candidates': [],
        'email': {'value': None, 'status': 'not_found', 'evidence': []},
        'phone': {'value': None, 'status': 'not_found', 'evidence': []},
        'office': {'value': None, 'status': 'not_found', 'evidence': []},
        'papers_from_homepage': [],
        'papers_from_index': [],
        'paper_scope': None,
        'failures': [],
        'traces': [],
        'model_calls': 0,
        'model_usage': [],
    }


def trace(person: Dict[str, Any], step: str, detail: Optional[str] = None, **extra: Any) -> None:
    item = {'step': step, 'detail': detail}
    item.update({k: v for k, v in extra.items() if v is not None})
    person['traces'].append(item)


def failure(person: Dict[str, Any], url: Optional[str], error_type: str, action: str = 'manual_review') -> None:
    person['failures'].append({'url': url, 'error_type': error_type, 'action': action})


def _filled(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, dict) and 'value' in value:
        return _filled(value['value'])
    if isinstance(value, dict) and 'url' in value:
        return bool(value['url'])
    if isinstance(value, dict) and 'values' in value:
        return bool(value['values'])
    if isinstance(value, list):
        return len(value) > 0
    return True


def _evidence_of(value: Any) -> List[Dict[str, Any]]:
    if isinstance(value, dict):
        return list(value.get('evidence') or [])
    if isinstance(value, list):
        return [ev for item in value for ev in (item.get('evidence') or [])]
    return []


def validate(person: Dict[str, Any]) -> List[str]:
    """返回无证据字段清单；空清单表示通过硬门槛 1。"""
    problems = []
    for field in EVIDENCED_FIELDS:
        value = person.get(field)
        if _filled(value) and not _evidence_of(value):
            problems.append(field)
    return problems


def save(person: Dict[str, Any], path: str) -> None:
    directory = os.path.dirname(os.path.abspath(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    handle = tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=directory, delete=False)
    try:
        json.dump(person, handle, ensure_ascii=False, indent=2)
        handle.write('\n')
        handle.close()
        os.replace(handle.name, path)
    except Exception:
        handle.close()
        if os.path.exists(handle.name):
            os.unlink(handle.name)
        raise


def load(path: str) -> Dict[str, Any]:
    with open(path, encoding='utf-8') as handle:
        return json.load(handle)


def slug(sample_id: str) -> str:
    return sample_id.replace('/', '__')
