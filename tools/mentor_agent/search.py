"""搜索式主页发现：把模型返回的文字解析成候选 URL。

接口的 `enable_search` 只把网页内容塞进提示，不返回结构化来源列表，所以模型正文里的
链接可能虚构。这里只负责"提议"，任何地址都必须交给 :func:`verify.verify_candidate`
真实抓取验证后才算数。
"""

from __future__ import annotations

import re
from typing import List
from urllib.parse import urlsplit, urlunsplit

URL_PATTERN = re.compile(r'https?://[^\s<>"\'）)】\]]+')

TRIM = '.,;:!?，。；：！？、'


RULE = ('只输出搜索结果中原文出现过、可逐字复制的 http(s) 链接，每行一个，最多 3 个；'
        '不要构造、拼接或推测网址；搜索结果里没有出现链接时就只输出 NONE。')


def homepage_query(name: str, unit: str) -> str:
    return ('请搜索北京大学%s教师"%s"的公开个人主页或课题组主页。%s' % (unit, name, RULE))


def profile_query(name: str, unit: str, clue: str = '') -> str:
    return ('请搜索北京大学%s教师"%s"的公开个人主页、Google Scholar 档案或论文列表页%s。%s'
            % (unit, name, clue, RULE))


def extract_urls(text: str, limit: int = 3) -> List[str]:
    if not text:
        return []
    found = []
    for raw in URL_PATTERN.findall(text):
        url = normalize(raw)
        if url and url not in found:
            found.append(url)
        if len(found) >= limit:
            break
    return found


def normalize(url: str) -> str:
    url = url.strip().rstrip(TRIM)
    if not url or len(url) > 2083 or any(char.isspace() or ord(char) < 32 for char in url):
        return ''
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return ''
    if (parts.scheme not in ('http', 'https') or not parts.hostname
            or port == 0 or any(char in parts.hostname for char in '%\\<>"')):
        return ''
    if parts.username or parts.password:
        return ''
    # 去掉片段，保留查询参数（部分站点靠参数区分文章）
    return urlunsplit((parts.scheme, parts.netloc, parts.path, parts.query, ''))


def is_scholar(url: str) -> bool:
    host = urlsplit(url).netloc.lower()
    return host.endswith('scholar.google.com') or host.endswith('scholar.google.com.hk')
