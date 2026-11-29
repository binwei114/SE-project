"""跨院系同一自然人的归并。

只在"姓名相同且共享强身份链接"时合并：个人主页地址、邮箱、或同一条目记录。仅同名不合并，
因为北大八个单位里同名不同人并不罕见，误合并比漏合并更难挽回。
"""

from __future__ import annotations

from typing import Any, Dict, List, Sequence
from urllib.parse import urlsplit

from .result import record_keys
from .search import normalize


def _strong_links(person: Dict[str, Any]) -> set:
    links = set()
    for url in (person.get('entry_url'), (person.get('homepage') or {}).get('url')):
        normalized = normalize(url or '')
        if normalized:
            parts = urlsplit(normalized)
            default = 443 if parts.scheme == 'https' else 80
            port = f':{parts.port}' if parts.port not in (None, default) else ''
            query = '?' + parts.query if parts.query else ''
            links.add('url:' + parts.hostname.rstrip('.') + port + parts.path.rstrip('/') + query)
    email = (person.get('email') or {}).get('value')
    if email and email.strip():
        links.add('email:' + email.strip().lower())
    return links


def merge(people: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    parent = list(range(len(people)))
    keys = record_keys(people)

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    by_name: Dict[str, List[int]] = {}
    for index, person in enumerate(people):
        by_name.setdefault(person['name'], []).append(index)

    merged_evidence: List[Dict[str, Any]] = []
    for name, indexes in by_name.items():
        if len(indexes) < 2:
            continue
        for i in range(len(indexes)):
            for j in range(i + 1, len(indexes)):
                left, right = indexes[i], indexes[j]
                shared = _strong_links(people[left]) & _strong_links(people[right])
                if shared:
                    union(left, right)
                    merged_evidence.append({
                        'name': name,
                        'members': [keys[left], keys[right]],
                        'evidence': sorted(shared),
                    })

    groups: Dict[int, List[str]] = {}
    for index, key in enumerate(keys):
        groups.setdefault(find(index), []).append(key)

    duplicates = [g for g in groups.values() if len(g) > 1]
    return {
        'record_count': len(people),
        'natural_count': len(groups),
        'duplicate_groups': sorted(duplicates),
        'merge_evidence': merged_evidence,
        'unmerged_same_name': _unmerged(by_name),
    }


def _unmerged(by_name: Dict[str, List[int]]) -> List[str]:
    out = []
    for name, indexes in by_name.items():
        if len(indexes) > 1:
            out.append(name)
    return sorted(out)
