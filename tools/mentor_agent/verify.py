"""候选主页验证：任何来源给出的地址都要真实抓取并由页面本身作证。

身份证据按 ADR-0002 计：姓名命中是必要条件；单位、邮箱、北大域名、官网明确链接
至少再命中一条，才算这位教师的个人主页。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from tools.mentor_collector.fetch import FetchError
from tools.mentor_collector.names import CJK_SPACES

from bs4 import BeautifulSoup

from . import deep, pages

# 目录/名录页面上会出现大量人名，容易被误判成某人的主页。
DIRECTORY_WORDS = (
    '师资队伍', '教师队伍', '师资', '教师名录', '教职员工', '全体成员', '人员名单', '名录',
    '列表', '目录', 'Faculty', 'People', 'Directory', 'Members', 'Staff',
)


def _prominence(page: Dict[str, Any], name: str):
    """姓名出现在页面标题或一级标题里，才算"这是某个人的页面"。

    只要求"页面里出现过姓名"会放进一大批招生页、招聘页、新闻页——它们都含教师姓名，
    也都在 pku.edu.cn 域内，两条证据轻松凑齐。
    """
    soup = page.get('soup')
    if soup is None:
        return None
    title = soup.title.get_text(' ', strip=True) if soup.title else ''
    if name.casefold() in CJK_SPACES.sub('', title).casefold():
        return 'title'
    for heading in soup.find_all(['h1', 'h2']):
        if name.casefold() in CJK_SPACES.sub('', heading.get_text(' ', strip=True)).casefold():
            return 'heading'
    return None


# 个人资料页才有的结构性标记；新闻稿、招聘公告、名录页通常凑不够两个。
PROFILE_MARKERS = (
    '职称', '研究方向', '研究领域', '研究兴趣', '电子邮箱', '电子邮件', '个人简介',
    '教育背景', '教育经历', '学术成果', '论文', '招生', '联系方式', '办公电话',
    'Biography', 'Research Interests', 'Publications', 'Education',
)


def profile_markers(page: Dict[str, Any]) -> int:
    text = page.get('text') or ''
    return sum(1 for marker in PROFILE_MARKERS if marker in text)


def _is_directory(page: Dict[str, Any], name: str) -> bool:
    soup = page.get('soup')
    title = ''
    if soup is not None and soup.title is not None:
        title = soup.title.get_text(' ', strip=True)
    title_head = title
    for delimiter in (' - ', '-', '—', '|', '｜'):
        title_head = title_head.partition(delimiter)[0]
    if name.casefold() in CJK_SPACES.sub('', title_head).casefold():
        return False
    for word in DIRECTORY_WORDS:
        if word.lower() in title.lower():
            return True
    return False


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
    if ''.join(name.split()).casefold() not in compact.casefold():
        return {'ok': False, 'url': page['url'], 'reason': 'name_absent', 'evidences': [], 'page': page}
    if not official_link:
        if _is_directory(page, name):
            return {'ok': False, 'url': page['url'], 'reason': 'directory_page',
                    'evidences': [], 'page': page}
        prominence = _prominence(page, name)
        if prominence is None:
            return {'ok': False, 'url': page['url'], 'reason': 'name_not_prominent',
                    'evidences': [], 'page': page}
        if profile_markers(page) < 2:
            return {'ok': False, 'url': page['url'], 'reason': 'not_a_profile_page',
                    'evidences': [], 'page': page}
    else:
        prominence = 'official'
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
        'prominence': prominence,
        'page': page,
    }
    return result


def identity_evidence(result: Dict[str, Any]) -> Optional[str]:
    """把验证结果压成一句可写进证据的说明，验证失败返回 None。"""
    if not result.get('ok'):
        return None
    return '抓取成功且命中：' + '、'.join(result.get('evidences', []))
