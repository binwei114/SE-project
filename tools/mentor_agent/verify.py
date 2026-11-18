"""候选主页验证：任何来源给出的地址都要真实抓取并由页面本身作证。

身份证据按 ADR-0002 计：姓名命中是必要条件；单位、邮箱、北大域名、官网明确链接
至少再命中一条，才算这位教师的个人主页。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from tools.mentor_collector.fetch import FetchError

from . import deep, pages


def verify_candidate(url: str, *, name: str, unit: str, fetcher,
                     known_emails: Sequence[str] = (),
                     official_link: bool = False, gateway=None) -> Dict[str, Any]:
    try:
        page = deep.deep_read(url, fetcher=fetcher, gateway=gateway)
    except FetchError as error:
        return {'ok': False, 'url': url, 'reason': error.status, 'evidences': []}

    text = page['text']
    compact = ''.join(text.split())
    evidences: List[str] = []
    if name not in compact and name not in text:
        return {'ok': False, 'url': page['url'], 'reason': 'name_absent', 'evidences': [], 'page': page}
    evidences.append('name')
    if unit and unit in compact:
        evidences.append('unit')
    lowered = text.lower()
    for email in known_emails:
        if email and email.lower() in lowered:
            evidences.append('email')
            break
    if pages.is_pku(page['url']):
        evidences.append('pku_domain')
    if official_link:
        evidences.append('official_link')

    ok = official_link or len(evidences) >= 2
    result = {
        'ok': ok,
        'url': page['url'],
        'reason': None if ok else 'insufficient_identity',
        'evidences': evidences,
        'page': page,
    }
    return result


def identity_evidence(result: Dict[str, Any]) -> Optional[str]:
    """把验证结果压成一句可写进证据的说明，验证失败返回 None。"""
    if not result.get('ok'):
        return None
    return '抓取成功且命中：' + '、'.join(result.get('evidences', []))
