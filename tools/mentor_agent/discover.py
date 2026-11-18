"""主页发现：官网明确链接优先，其次搜索并验证，最后学术档案兜底。

调用方负责预算；本模块在预算耗尽时向上抛 :class:`gateway.BudgetExhausted`。
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence
from urllib.parse import urljoin, urlsplit

from . import pages, search, verify

GENERIC_ANCHORS = {
    '北京大学', '北大', '学校主页', '返回首页', '首页', 'English', 'English Version',
    '联系我们', '网站地图', '更多', '详情', '查看详情',
}
GENERIC_HOSTS = {'www.pku.edu.cn', 'pku.edu.cn', 'news.pku.edu.cn', 'weibo.com', 'mp.weixin.qq.com'}


def homepage_links(entry_page: Dict[str, Any], entry_url: str) -> List[str]:
    """官网条目页上"明确链接的个人主页"：跨域或 /~user/ 形式，且锚文本不是通用导航。"""
    soup = entry_page.get('soup')
    if soup is None:
        return []
    entry_host = pages.host(entry_url)
    found: List[str] = []
    # 正文里的"个人主页：http://..."同样算官网明确链接
    for match in re.finditer(r'(?:个人主页|课题组主页|主页|Homepage|Home ?Page)\s*[:：]\s*(https?://[^\s<>"\'）)】]+)',
                             entry_page.get('text') or '', re.I):
        url = search.normalize(match.group(1))
        if url and url not in found and urlsplit(url).netloc.lower() not in GENERIC_HOSTS:
            found.append(url)
    for anchor in soup.find_all('a', href=True):
        text = anchor.get_text(' ', strip=True)
        if text in GENERIC_ANCHORS:
            continue
        url = search.normalize(urljoin(entry_url, anchor['href']))
        if not url:
            continue
        host = urlsplit(url).netloc.lower()
        if host in GENERIC_HOSTS or re.match(r'^\d+\.\d+\.\d+\.\d+', host):
            continue
        if host == entry_host and '/~' not in urlsplit(url).path:
            continue
        if url == entry_url or url in found:
            continue
        found.append(url)
        if len(found) >= 2:
            break
    return found


def discover(person: Dict[str, Any], entry_page: Optional[Dict[str, Any]], *, fetcher,
             gateway=None, known_emails: Sequence[str] = (), entry_url: Optional[str] = None,
             max_candidates: int = 3) -> Dict[str, Any]:
    """返回 {'homepage': {...}|None, 'candidates': [...], 'failures': [...]}。"""
    candidates: List[Dict[str, Any]] = []
    failures: List[Dict[str, Any]] = []

    def try_url(url: str, *, basis: str, tier: str, official: bool) -> Optional[Dict[str, Any]]:
        result = verify.verify_candidate(
            url, name=person['name'], unit=person['unit'], fetcher=fetcher,
            known_emails=known_emails, official_link=official)
        if result['ok']:
            return {
                'url': result['url'],
                'basis': basis,
                'tier': tier,
                'evidence': {
                    'url': result['url'],
                    'snippet': verify.identity_evidence(result) or '',
                    'method': 'search' if tier == 'T3' else 'rule',
                },
                'page': result.get('page'),
            }
        if result.get('reason') and result['reason'] != 'name_absent':
            failures.append({'url': url, 'error_type': result['reason'], 'action': 'manual_review'})
        candidates.append({'url': url, 'reason': result.get('reason'), 'basis': basis})
        return None

    if entry_page and entry_url:
        for url in homepage_links(entry_page, entry_url):
            found = try_url(url, basis='official_linked', tier='T2', official=True)
            if found:
                return {'homepage': found, 'candidates': candidates, 'failures': failures}

    if gateway is None:
        return {'homepage': None, 'candidates': candidates, 'failures': failures}

    try:
        text = gateway.search(search.homepage_query(person['name'], person['unit']))
    except ValueError:
        return {'homepage': None, 'candidates': candidates, 'failures': failures}
    for url in search.extract_urls(text, limit=max_candidates):
        if search.is_scholar(url):
            candidates.append({'url': url, 'reason': 'scholar_profile', 'basis': 'scholar_fallback'})
            continue
        found = try_url(url, basis='search_verified', tier='T3', official=False)
        if found:
            return {'homepage': found, 'candidates': candidates, 'failures': failures}

    # 兜底：学术档案。反爬失败时只留候选，不写入 homepage 字段。
    try:
        text = gateway.search(search.profile_query(person['name'], person['unit'], '（找不到个人主页时）'))
    except ValueError:
        return {'homepage': None, 'candidates': candidates, 'failures': failures}
    for url in search.extract_urls(text, limit=max_candidates):
        if not search.is_scholar(url):
            continue
        found = try_url(url, basis='scholar_fallback', tier='T3', official=False)
        if found:
            return {'homepage': found, 'candidates': candidates, 'failures': failures}
    return {'homepage': None, 'candidates': candidates, 'failures': failures}
