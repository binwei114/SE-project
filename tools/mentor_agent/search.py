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


def homepage_query(name: str, unit: str) -> str:
    return (
        '请搜索北京大学%s教师"%s"的公开个人主页或课题组主页。'
        '只输出最可能的 3 个主页地址，每行一个完整 http(s) 链接，不要输出其他文字。'
        '如果找不到，只输出 NONE。' % (unit, name)
    )


def profile_query(name: str, unit: str, clue: str = '') -> str:
    return (
        '请搜索北京大学%s教师"%s"的公开个人主页、Google Scholar 档案或常用论文列表页%s。'
        '只输出最可能的 3 个地址，每行一个完整 http(s) 链接，不要输出其他文字。'
        '如果找不到，只输出 NONE。' % (unit, name, clue)
    )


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
    parts = urlsplit(url)
    if parts.scheme not in ('http', 'https') or not parts.hostname:
        return ''
    if parts.username or parts.password:
        return ''
    # 去掉片段，保留查询参数（部分站点靠参数区分文章）
    return urlunsplit((parts.scheme, parts.netloc, parts.path, parts.query, ''))


def is_scholar(url: str) -> bool:
    host = urlsplit(url).netloc.lower()
    return host.endswith('scholar.google.com') or host.endswith('scholar.google.com.hk')
