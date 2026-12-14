"""按人原子的补全结果记录：字段、证据、失败与轨迹。

每条记录单独落盘，批次目录只保存索引与报告，因此中断后可以只重跑未完成的人。
字段值为空表示"未提供/未查到"，与"抽取出空字符串"不是一回事；所有非空字段都必须
带来源证据，由 :func:`validate` 检查。
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

from tools.mentor_collector.names import clean_person_name

SCHEMA_VERSION = 1
# 单个文件名的 UTF-8 字节上限（常见文件系统 255 字节，预留 '.json' 等后缀空间）
MAX_SLUG_BYTES = 240

# 需要证据的非空字段路径
EVIDENCED_FIELDS = (
    'title',
    'major',
    'employer_unit',
    'topics',
    'academic_services',
    'courses',
    'standard_directions',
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
    person = {
        'schema_version': SCHEMA_VERSION,
        'sample_id': sample['sample_id'],
        'entrance_id': sample.get('entrance_id'),
        'name': sample['name'],
        'college_id': sample['college_id'],
        'unit': sample['unit'],
        'unit_role': sample.get('unit_role', 'employer'),
        'entry_url': (sample.get('entry_urls') or [None])[0],
        'entry_basis': None,
        'status': 'pending',
        'gate': {'status': 'unknown', 'quote': None, 'source_url': None},
        'title': {'value': None, 'evidence': []},
        'research_directions': {'values': [], 'evidence': []},
        'topics': {'values': [], 'evidence': []},
        'academic_services': {'values': [], 'evidence': []},
        'courses': {'values': [], 'evidence': []},
        'standard_directions': {'values': [], 'evidence': []},
        'major': {'value': None, 'evidence': []},
        'employer_unit': {'value': None, 'evidence': []},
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

    normalize_identity(person, sample)
    return person


def normalize_identity(person, sample=None):
    """Update identity metadata while preserving the spelling used by legacy files."""
    sample = sample or person
    old_id = person['sample_id']
    raw = sample.get('raw_name') or person.get('raw_name') or sample['name']
    name, title = clean_person_name(raw)
    person['name'] = name
    person['raw_name'] = raw
    prefix = old_id.partition('/')[0]
    person['sample_id'] = f'{prefix}/{name}' if '/' in old_id else old_id
    raw_id = sample.get('raw_sample_id') or person.get('raw_sample_id')
    if not raw_id and '/' in old_id and raw != name:
        raw_id = old_id if old_id != person['sample_id'] else f'{prefix}/{raw}'
    if raw_id:
        person['raw_sample_id'] = raw_id
    person['title_hint'] = sample.get('title_hint') or person.get('title_hint') or title
    for field in ('title_hint_evidence', 'directories', 'cross_entry_urls', 'cross_employer_unit',
                  'unit_role'):
        if field in sample:
            person[field] = sample[field]


def raw_sample_id(person):
    return person.get('raw_sample_id') or person['sample_id']


def record_keys(people):
    counts = Counter(person['sample_id'] for person in people)
    return [raw_sample_id(person) if counts[person['sample_id']] > 1 else person['sample_id']
            for person in people]


def person_path(directory, sample_id):
    return Path(directory) / (slug(sample_id) + '.json')


def cached_path(directory, person, key=None):
    path = person_path(directory, key or person['sample_id'])
    if path.exists():
        return path
    fallback = person_path(directory, raw_sample_id(person))
    if fallback.exists():
        return fallback
    if key and key != person['sample_id']:
        canonical = person_path(directory, person['sample_id'])
        if canonical.exists():
            try:
                existing = load(canonical)
                normalize_identity(existing)
                if raw_sample_id(existing) == key:
                    return canonical
            except (KeyError, ValueError, OSError):
                pass
    return path


def load_batch(batch_dir, entrances_path=None):
    """Load canonical or raw-name files, retaining distinct legacy records for homonyms."""
    from .sample import build_all

    batch = Path(batch_dir)
    index_path = batch / 'index.json'
    index = load(index_path) if index_path.exists() else {}
    directory = batch / 'people'
    people = {}
    for path in sorted(directory.glob('*.json')):
        record = load(path)
        normalize_identity(record)
        key = raw_sample_id(record)
        canonical = person_path(directory, record['sample_id'])
        if path == canonical or key not in people:
            people[key] = record

    if entrances_path:
        entrances = load(entrances_path)
        if not index.get('scope'):
            index['scope'] = entrances.get('scope')
        samples = build_all(entrances)['people']
        by_entrance = {person['entrance_id']: person for person in people.values() if person.get('entrance_id')}
        for key, sample in zip(record_keys(samples), samples):
            person = by_entrance.get(sample['entrance_id']) or people.get(raw_sample_id(sample))
            if person is None and key == sample['sample_id']:
                person = people.get(key)
            if person is not None:
                normalize_identity(person, sample)
    return list(people.values()), index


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
        return [ev for item in value for ev in (
            [item['evidence']] if isinstance(item.get('evidence'), dict) else item.get('evidence') or []
        )]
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
    value = sample_id.replace('/', '__')
    if len(value.encode('utf-8')) <= MAX_SLUG_BYTES:
        return value
    digest = hashlib.sha1(sample_id.encode('utf-8')).hexdigest()[:8]
    suffix = '--' + digest
    budget = MAX_SLUG_BYTES - len(suffix)
    head = value
    while len(head.encode('utf-8')) > budget:
        head = head[:-1]
    return head + suffix
