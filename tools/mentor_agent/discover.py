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


LABEL = re.compile(r'个人主页|课题组主页|课题组网站|实验室主页|实验室网站|主页|Home ?Page|Homepage|Personal|Lab ?Website', re.I)


TEXT_LINK = re.compile(
    r'(?:(?:' + LABEL.pattern + r')\s*[:：]|publications?\s+refer\s+to\s*[:：]?)\s*'
    r'(?P<url>https?://[^\s<>"\'）)】]+|(?:[a-z0-9-]+\.)+[a-z]{2,}'
    r'(?::\d+)?(?:[/?#][^\s<>"\'）)】]*)?)', re.I)


def homepage_url(url: str) -> bool:
    if not search.normalize(url):
        return False
    domain = pages.host(url)
    return (domain not in GENERIC_HOSTS and not search.is_scholar(url)
            and not re.fullmatch(r'\d+\.\d+\.\d+\.\d+', domain)
            and pages.classify_url(url) == 'personal_homepage')


def homepage_links(entry_page: Dict[str, Any], entry_url: str) -> List[Dict[str, str]]:
    """Read explicit personal homepage labels in the text and linked anchors."""
    found = {}

    def add(raw, label, schemeless=False):
        url = search.normalize('https://' + raw if schemeless else raw)
        if homepage_url(url) and url not in found:
            found[url] = {'url': url, 'label': label}
            if schemeless:
                found[url]['fallback_url'] = 'http://' + url[len('https://'):]

    for match in TEXT_LINK.finditer(entry_page.get('text') or ''):
        raw = match['url']
        add(raw, match.group(0).strip(), '://' not in raw)

    soup = entry_page.get('soup')
    if soup is not None:
        for anchor in soup.find_all('a', href=True):
            label = anchor.get_text(' ', strip=True)
            if label and label not in GENERIC_ANCHORS and LABEL.search(label):
                href = anchor['href'].strip()
                match = TEXT_LINK.fullmatch('Homepage: ' + href)
                if match and '://' not in href and not re.match(r'[^/]+\.(?:html?|php|aspx?)(?:[/?#]|$)', href, re.I):
                    add(href, label, True)
                else:
                    add(urljoin(entry_url, href), label)
    return list(found.values())[:2]


def read_homepage(link, *, fetcher, gateway=None):
    try:
        return deep.deep_read(link['url'], fetcher=fetcher, gateway=gateway)
    except FetchError:
        if 'fallback_url' not in link:
            raise
        return deep.deep_read(link['fallback_url'], fetcher=fetcher, gateway=gateway)


def _homepage_rank(item: Dict[str, Any]):
    url = item['url']
    title_hit = 0 if item.get('prominence') == 'title' else 1
    return (title_hit, urlsplit(url).path.count('/'), len(url))


def discover(person: Dict[str, Any], entry_page: Optional[Dict[str, Any]], *, fetcher,
             searcher=None, gateway=None, known_emails: Sequence[str] = (),
             entry_url: Optional[str] = None, max_candidates: int = 4,
             english: bool = True) -> Dict[str, Any]:
    candidates: List[Dict[str, Any]] = []
    failures: List[Dict[str, Any]] = []
    discovered_entry = None

    def outcome(homepage=None):
        return {'homepage': homepage, 'candidates': candidates, 'failures': failures,
                'discovered_entry': discovered_entry}

    def linked_home(page, url):
        if page is None or not url:
            return None
        for link in homepage_links(page, url):
            try:
                home = read_homepage(link, fetcher=fetcher, gateway=gateway)
            except FetchError as error:
                failures.append({'url': link['url'], 'error_type': error.status,
                                 'action': 'manual_review'})
                reason = error.status
            else:
                if home['text'].strip() and homepage_url(home['url']):
                    return {
                        'url': home['url'], 'basis': 'official_linked', 'tier': 'T2',
                        'evidence': {'url': url, 'snippet': '官网条目页标注为个人主页：' + link['label'],
                                     'method': 'rule'},
                        'page': home,
                    }
                reason = 'empty_page' if not home['text'].strip() else 'official_entry_page'
            candidates.append({'url': link['url'], 'reason': reason, 'basis': 'official_linked'})
        return None

    def try_url(url, unit, basis):
        result = verify.verify_candidate(url, name=person['name'], unit=unit, fetcher=fetcher,
                                         known_emails=known_emails, gateway=gateway)
        if result['ok']:
            return result
        if result.get('reason') and result['reason'] != 'name_absent':
            failures.append({'url': url, 'error_type': result['reason'], 'action': 'manual_review'})
        candidates.append({'url': url, 'reason': result.get('reason'), 'basis': basis})
        return None

    def verified_home(result):
        return {
            'url': result['url'], 'basis': 'search_verified', 'tier': 'T3',
            'evidence': {'url': result['url'], 'snippet': verify.identity_evidence(result),
                         'method': 'search'},
            'page': result.get('page'),
        }

    if entry_page and entry_url and homepage_url(entry_page['url']):
        return outcome({
            'url': entry_page['url'], 'basis': 'official_linked', 'tier': 'T2',
            'evidence': {'url': entry_url, 'snippet': person['name'], 'method': 'rule'},
            'page': entry_page,
        })

    home = linked_home(entry_page, entry_url)
    if home:
        return outcome(home)
    if not entry_url:
        for url in person.get('cross_entry_urls') or []:
            if not search.normalize(url) or not pages.is_pku(url):
                continue
            result = try_url(url, '', 'cross_college_entry')
            if result and pages.is_pku(result['url']):
                if pages.classify_url(result['url']) == 'official_entry':
                    discovered_entry = {'url': result['url'], 'basis': 'cross_college_entry',
                                        'page': result.get('page')}
                    home = linked_home(discovered_entry['page'], discovered_entry['url'])
                    if home:
                        return outcome(home)
                    break
                if homepage_url(result['url']):
                    return outcome(verified_home(result))

    if searcher is None:
        return outcome()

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

    seen = set()

    def verify_all(urls):
        nonlocal discovered_entry
        homepages, entries = [], []
        for url in urls[:max_candidates * 2]:
            if url in seen or not search.normalize(url):
                continue
            seen.add(url)
            if search.is_scholar(url):
                candidates.append({'url': url, 'reason': 'scholar_profile', 'basis': 'scholar_fallback'})
                continue
            if pages.host(url) in GENERIC_HOSTS:
                continue
            found = try_url(url, person['unit'], 'search_verified')
            if not found or pages.host(found['url']) in GENERIC_HOSTS or search.is_scholar(found['url']):
                continue
            if homepage_url(found['url']):
                homepages.append(found)
                candidates.append({'url': found['url'], 'reason': None, 'basis': 'search_verified',
                                   'verified': True, 'evidence': verified_home(found)['evidence']})
            elif pages.classify_url(found['url']) == 'official_entry':
                entries.append(found)
                candidates.append({'url': found['url'], 'reason': 'official_entry_page',
                                   'basis': 'search_verified', 'verified': True})
        if entries and not entry_url and discovered_entry is None:
            best = min(entries, key=_homepage_rank)
            discovered_entry = {'url': best['url'], 'basis': 'search_official_entry',
                                'page': best.get('page')}
            home = linked_home(discovered_entry['page'], discovered_entry['url'])
            if home:
                return home
        return verified_home(min(homepages, key=_homepage_rank)) if homepages else None

    home = verify_all(collect(search_providers.queries_for(person['name'], person['unit'])))
    if not home and english:
        home = verify_all(collect(search_providers.english_queries(person['name'])))
    return outcome(home)
