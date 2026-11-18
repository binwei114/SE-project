"""论文集：主页／条目页列出的论文与学术索引补全的论文分别保留。

两层永不合并成"论文总数"：主页列出的常常只是代表作，索引补全的又可能受同名影响，
合并会让读者把代表作误读成完整发表记录。
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Sequence
from urllib.parse import urljoin
from urllib.request import Request

from bs4 import BeautifulSoup

from tools.mentor_collector.http import secure_open

PAPER_HEADING = re.compile(r'论文|发表|论著|Publications?|Selected\s+Papers?|Papers?', re.I)
HOLLOW = re.compile(r'^(更多|more|详情|查看|下载|pdf|link|链接|首页|上一页|下一页)$', re.I)
OPENALEX = 'https://api.openalex.org'


def _is_heading(node) -> bool:
    if node.name not in ('h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'strong', 'b'):
        return False
    text = node.get_text(' ', strip=True)
    return 0 < len(text) <= 30 and bool(PAPER_HEADING.search(text))


def heading(soup: Optional[BeautifulSoup]):
    if soup is None:
        return None
    for node in soup.find_all(['h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'strong', 'b', 'p', 'div']):
        if node.name in ('p', 'div'):
            # 段落式小标题：整段文字很短且命中标题词
            text = node.get_text(' ', strip=True)
            if 0 < len(text) <= 14 and PAPER_HEADING.search(text) and node.find('a') is None:
                return node
            continue
        if _is_heading(node):
            return node
    return None


def from_page(page: Dict[str, Any], limit: int = 80) -> List[Dict[str, Any]]:
    """从已有页面里抽取论文条目，保留标题、年份与原文链接；缺失不补造。"""
    soup = page.get('soup')
    if soup is None:
        return []
    node = heading(soup)
    if node is None:
        return []
    items: List[Dict[str, Any]] = []
    seen = set()
    for item in node.find_all_next(['li', 'tr', 'p']):
        if item.name in ('h1', 'h2', 'h3', 'h4', 'h5', 'h6') and len(item.get_text(strip=True)) < 30:
            break
        text = item.get_text(' ', strip=True)
        if not text or len(text) < 8:
            continue
        link = item.find('a', href=True)
        title = (link.get_text(' ', strip=True) if link else text) or ''
        if not title or len(title) < 8 or HOLLOW.match(title):
            continue
        year = re.search(r'\b(19\d{2}|20\d{2})\b', text)
        url = urljoin(page['url'], link['href']) if link else None
        # 必须有链接或年份之一：期刊/会议列表、"论文专著"这类小标题下的普通条目不能当论文。
        if not link and not year:
            continue
        if len(title) > 200:
            continue
        if not link and text.count('，') + text.count(',') >= 3:
            continue
        key = title.lower()
        if key in seen:
            continue
        seen.add(key)
        items.append({
            'title': title,
            'year': int(year.group()) if year else None,
            'url': url,
            'source_url': page['url'],
            'evidence': {'url': page['url'], 'snippet': text[:300], 'method': 'rule'},
        })
        if len(items) >= limit:
            break
    return items


def _get_json(url: str, opener=None) -> Dict[str, Any]:
    request = Request(url, headers={'User-Agent': 'PKUMentorAgent/1.0 (local research)'})
    with (opener or secure_open)(request, timeout=30) as response:
        return json.load(response)


PKU_INSTITUTION = 'I20231570'


def openalex_author(name: str, unit: str, *, opener=None) -> Optional[Dict[str, Any]]:
    """按姓名 + 北大机构找 OpenAlex 作者。

    不再接受"唯一同名作者"：实测同名误配会把安徽医科大学的陈薇当成北大陈薇，
    给一位文学教授挂上 240 篇医学论文。姓名与机构必须同时命中。
    """
    from urllib.parse import quote
    query = ('/authors?filter=last_known_institutions.id:' + PKU_INSTITUTION +
             ',display_name.search:' + quote(name) + '&per-page=10')
    data = _get_json(OPENALEX + query, opener=opener)
    for author in data.get('results', []):
        if author.get('display_name') != name:
            continue
        institutions = [i.get('display_name', '') for i in (author.get('last_known_institutions') or [])]
        if any(('北京大学' in inst) or ('peking' in inst.lower()) for inst in institutions):
            return dict(author, _identity='pku_institution')
    return None


def from_openalex(name: str, unit: str, *, limit: int = 30, opener=None) -> Dict[str, Any]:
    author = openalex_author(name, unit, opener=opener)
    if not author:
        return {'papers': [], 'author_id': None, 'identity': None}
    author_id = (author.get('id') or '').rsplit('/', 1)[-1]
    if not author_id:
        return {'papers': [], 'author_id': None, 'identity': None}
    url = (OPENALEX + '/works?filter=author.id:' + author_id +
           '&per-page=' + str(limit) + '&sort=cited_by_count:desc'
           '&select=title,publication_year,doi,primary_location')
    works = _get_json(url, opener=opener).get('results', [])
    papers = []
    for work in works:
        title = work.get('title')
        if not title:
            continue
        location = work.get('primary_location') or {}
        link = location.get('landing_page_url') or work.get('doi')
        papers.append({
            'title': title,
            'year': work.get('publication_year'),
            'url': link,
            'source_url': OPENALEX + '/works/' + (work.get('id') or '').rsplit('/', 1)[-1],
            'evidence': {'url': OPENALEX, 'snippet': title, 'method': 'index'},
        })
    return {'papers': papers, 'author_id': author_id, 'identity': author.get('_identity')}
