"""论文集：主页／条目页列出的论文与学术索引补全的论文分别保留。

两层永不合并成"论文总数"：主页列出的常常只是代表作，索引补全的又可能受同名影响，
合并会让读者把代表作误读成完整发表记录。
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin
from urllib.request import Request

from bs4 import BeautifulSoup

from tools.mentor_collector.extract import SECTION_HEADING, clean_content
from tools.mentor_collector.http import secure_open

PAPER_HEADING = re.compile(r'论文|发表|论著|代表作|Publications?|Selected\s+Papers?|Papers?|Journal Articles?|Conference Papers?', re.I)
HOLLOW = re.compile(r'^(更多|more|详情|查看|下载|pdf|link|链接|首页|上一页|下一页)$', re.I)
YEAR = re.compile(r'(?<!\d)(19\d{2}|20\d{2})(?!\d)')
DOI_URL = re.compile(r'https?://doi\.org/[^\s<>"，；。]+', re.I)
CITATION = re.compile(
    r'[.。]|\b(?:doi|journal|conference|proceedings|transactions|vol(?:ume)?|pp)\b|'
    r'期刊|学报|会议|[（(](?:19|20)\d{2}[）)]|\d+\s*[:：]\s*\d+[-–]\d+', re.I)
PAPER_COUNT = re.compile(r'(?:发表|出版|共计|papers? published).*?\d+\s*(?:余|多)?\s*(?:篇|部)|'
                         r'\d+\s+(?:peer-reviewed\s+)?(?:papers|publications)\b', re.I)
OPENALEX = 'https://api.openalex.org'
HEADINGS = ('h1', 'h2', 'h3', 'h4', 'h5', 'h6')
HEADING_NODES = HEADINGS + ('strong', 'b', 'p', 'div')
ITEMS = ('li', 'tr', 'p')


def _is_heading(node) -> bool:
    if node.name not in HEADING_NODES:
        return False
    text = node.get_text(' ', strip=True).rstrip('：:')
    return (0 < len(text) <= 30 and bool(PAPER_HEADING.search(text))
            and not YEAR.search(text) and not PAPER_COUNT.search(text)
            and node.find('a') is None)


def heading(soup: Optional[BeautifulSoup]):
    if soup is not None:
        return next((node for node in soup.find_all(HEADING_NODES) if _is_heading(node)), None)
    return None


def from_page(page: Dict[str, Any], limit: int = 80) -> List[Dict[str, Any]]:
    """Extract linked papers and recognizable citations from bibliography sections."""
    if page.get('soup') is None or limit <= 0:
        return []
    soup = clean_content(page['soup'])
    items, seen = [], set()
    active = False
    for node in soup.find_all(HEADING_NODES + ITEMS):
        if _is_heading(node):
            active = True
            continue
        text = node.get_text(' ', strip=True)
        if node.name in HEADINGS and re.fullmatch(r'(?:19|20)\d{2}(?:年)?', text):
            continue
        if node.name in HEADINGS or (node.name in HEADING_NODES and SECTION_HEADING.fullmatch(text.rstrip('：:'))):
            active = False
            continue
        if not active or node.name not in ITEMS:
            continue
        if node.name == 'p' and node.find_parent(('li', 'tr')):
            continue
        if node.name == 'li' and node.find('li'):
            continue
        link = node.find('a', href=True)
        year = YEAR.search(text)
        if link:
            title = link.get_text(' ', strip=True)
            if len(title) < 8 or len(title) > 200 or HOLLOW.fullmatch(title):
                continue
            url = urljoin(page['url'], link['href'])
        else:
            # Short Chinese title + parenthesized year remains a supported citation format.
            short_citation = bool(re.fullmatch(r'[\u4e00-\u9fff]{8,}[（(](?:19|20)\d{2}[）)]', text))
            if (not year or not (20 <= len(text) <= 350 or short_citation)
                    or PAPER_COUNT.search(text) or not CITATION.search(text)):
                continue
            title = text
            doi = DOI_URL.search(text)
            url = doi.group().rstrip('.,;)]}') if doi else None
        key = ' '.join(title.casefold().split())
        if key in seen:
            continue
        seen.add(key)
        items.append({
            'title': title,
            'year': int(year.group()) if year else None,
            'url': url,
            'source_url': page['url'],
            'evidence': {'url': page['url'], 'snippet': text, 'method': 'rule'},
        })
        if len(items) == limit:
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
