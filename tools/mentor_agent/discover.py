"""主页发现：官网明确链接优先，其次搜索并验证，最后学术档案兜底。

调用方负责预算；本模块在预算耗尽时向上抛 :class:`gateway.BudgetExhausted`。
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence
from urllib.parse import urljoin, urlsplit

from tools.mentor_collector.fetch import FetchError

from . import deep, pages, search, search_providers, verify

GENERIC_ANCHORS = {
    '北京大学', '北大', '学校主页', '返回首页', '首页', 'English', 'English Version',
    '联系我们', '网站地图', '更多', '详情', '查看详情',
}
GENERIC_HOSTS = {'www.pku.edu.cn', 'pku.edu.cn', 'news.pku.edu.cn', 'weibo.com', 'mp.weixin.qq.com'}


LABEL = re.compile(r'个人主页|课题组主页|主页|Home ?Page|Homepage|Personal', re.I)


def homepage_links(entry_page: Dict[str, Any], entry_url: str) -> List[Dict[str, str]]:
    """官网条目页上被明确标注为个人主页的链接。

    只认页面自己写明"个人主页"的链接（含正文里的"个人主页：http://…"）。不按域名猜：
    早期版本把所有外链当候选，结果把会议室系统、实验室主页也拉进来验证，纯属浪费抓取。
    """
    soup = entry_page.get('soup')
    found: List[Dict[str, str]] = []
    seen = set()

    for match in re.finditer(r'(?:个人主页|课题组主页|主页|Home ?Page|Homepage)\s*[:：]\s*(https?://[^\s<>"\'）)】]+)',
                             entry_page.get('text') or '', re.I):
        url = search.normalize(match.group(1))
        if url and url not in seen and urlsplit(url).netloc.lower() not in GENERIC_HOSTS:
            seen.add(url)
            found.append({'url': url, 'label': match.group(0)[:60]})

    if soup is None:
        return found[:2]
    for anchor in soup.find_all('a', href=True):
        text = anchor.get_text(' ', strip=True)
        if not text or text in GENERIC_ANCHORS or not LABEL.search(text):
            continue
        url = search.normalize(urljoin(entry_url, anchor['href']))
        if not url or url in seen:
            continue
        host = urlsplit(url).netloc.lower()
        if host in GENERIC_HOSTS or re.match(r'^\d+\.\d+\.\d+\.\d+', host):
            continue
        seen.add(url)
        found.append({'url': url, 'label': text})
        if len(found) >= 2:
            break
    return found


def _homepage_rank(url: str, item: Dict[str, Any]):
    path = urlsplit(url).path
    depth = path.count('/')
    title_hit = 0 if item.get('prominence') == 'title' else 1
    return (title_hit, depth, len(url))


def discover(person: Dict[str, Any], entry_page: Optional[Dict[str, Any]], *, fetcher,
             searcher=None, gateway=None, known_emails: Sequence[str] = (),
             entry_url: Optional[str] = None, max_candidates: int = 4,
             english: bool = True) -> Dict[str, Any]:
    """返回 {'homepage': {...}|None, 'candidates': [...], 'failures': [...]}。"""
    candidates: List[Dict[str, Any]] = []
    failures: List[Dict[str, Any]] = []

    def try_url(url: str, *, basis: str, tier: str, official: bool) -> Optional[Dict[str, Any]]:
        result = verify.verify_candidate(
            url, name=person['name'], unit=person['unit'], fetcher=fetcher,
            known_emails=known_emails, official_link=official, gateway=gateway)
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
        for link in homepage_links(entry_page, entry_url):
            try:
                page = deep.deep_read(link['url'], fetcher=fetcher, gateway=gateway)
            except FetchError as error:
                failures.append({'url': link['url'], 'error_type': error.status,
                                 'action': 'manual_review'})
                candidates.append({'url': link['url'], 'reason': error.status,
                                   'basis': 'official_linked'})
                continue
            if not page['text'].strip():
                candidates.append({'url': link['url'], 'reason': 'empty_page',
                                   'basis': 'official_linked'})
                continue
            # T2 的身份依据是官网自己的标注，不要求目标页再出现中文姓名：
            # 大量教师主页只有英文名（如 caodg.github.io 全站不出现"曹东刚"）。
            return {'homepage': {
                'url': page['url'], 'basis': 'official_linked', 'tier': 'T2',
                'evidence': {'url': entry_url,
                             'snippet': '官网条目页标注为个人主页：' + link['label'],
                             'method': 'rule'},
                'page': page,
            }, 'candidates': candidates, 'failures': failures}

    if searcher is None:
        return {'homepage': None, 'candidates': candidates, 'failures': failures}

    def collect(queries: List[str]) -> List[str]:
        urls: List[str] = []
        for query in queries:
            try:
                results = searcher.search(query, limit=max_candidates)
            except search_providers.SearchError as error:
                failures.append({'url': None, 'error_type': 'search_' + error.status,
                                 'action': 'manual_review'})
                continue
            for item in results:
                if item['url'] not in urls:
                    urls.append(item['url'])
            if len(urls) >= max_candidates * 2:
                break
        return urls

    def verify_all(urls: List[str]) -> List[Dict[str, Any]]:
        verified: List[Dict[str, Any]] = []
        for url in urls[:max_candidates * 2]:
            if search.is_scholar(url):
                candidates.append({'url': url, 'reason': 'scholar_profile',
                                   'basis': 'scholar_fallback'})
                continue
            found = try_url(url, basis='search_verified', tier='T3', official=False)
            if found:
                verified.append(found)
        return verified

    verified = verify_all(collect(search_providers.queries_for(person['name'], person['unit'])))

    # 中文搜不到时换英文名再试一次：不少教师的英文主页排在中文查询结果之外。
    if not verified and english:
        english_queries = search_providers.english_queries(person['name'])
        if english_queries:
            verified = verify_all(collect(english_queries))

    if verified:
        # 同一个人的多个页面里，"最像主页"的那个通常是路径最浅、姓名在标题里的那个：
        # faculty.pku.edu.cn/xx/zh_CN/index.htm 比 .../kyxm/40973/content/xxx.htm 更合适。
        best = min(verified, key=lambda item: _homepage_rank(item['url'], item))
        return {'homepage': best, 'candidates': candidates, 'failures': failures}
    return {'homepage': None, 'candidates': candidates, 'failures': failures}
