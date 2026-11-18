"""统一搜索接口：适配器只负责"给出候选 URL"，采信与否仍由验证层决定。

设计约束（来自 ADR-0002）：搜索结果是**线索**，不是事实。任何适配器返回的地址都要经过
本地真实抓取与身份验证才写入字段，所以接口只需要保证 url/title/snippet 三个字段。

已实现：

- `SearxngProvider`：自建 SearXNG 的 JSON 接口（推荐，免费、可换引擎、可加 `site:` 限定）
- `QwenProvider`：复用模型接口的 `enable_search`，只从回答正文里抠链接（保底，覆盖差）

新增供应商只需继承 `SearchProvider` 并实现 `search()`，然后在 `build()` 里注册。
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Sequence
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request

from tools.mentor_collector.http import secure_open

from .gateway import Gateway
from .search import extract_urls, normalize

USER_AGENT = 'PKUMentorAgent/1.0 (local research; manual review)'

# 这些站点不是"个人主页"，但页面上常出现人名，验证层会被名字骗过去，所以在结果层就挡掉。
BLOCKED_HOSTS = (
    'baike.baidu.com', 'zhihu.com', 'zhuanlan.zhihu.com', 'weibo.com', 'douban.com',
    'linkedin.com', 'wikipedia.org', 'sohu.com', '163.com', 'sina.com.cn', 'qq.com',
    'x-mol.com', 'researchgate.net', 'scholar.google.com', 'dblp.org', 'aminer.cn',
    'letpub.com.cn', 'jobs.ac.cn', 'cnki.net', 'wanfangdata.com.cn',
)


class SearchError(Exception):
    def __init__(self, status: str):
        self.status = status
        super().__init__(status)


class SearchProvider:
    name = 'none'
    costs_model_budget = False

    def search(self, query: str, limit: int = 10) -> List[Dict[str, Any]]:
        raise NotImplementedError

    def available(self) -> bool:
        return True


def _is_blocked(url: str) -> bool:
    host = urlsplit(url).netloc.lower()
    if host.startswith('www.'):
        host = host[4:]
    return any(host == blocked or host.endswith('.' + blocked) for blocked in BLOCKED_HOSTS)


def normalize_results(items: Sequence[Dict[str, Any]], limit: int = 10) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    seen = set()
    for item in items or []:
        url = normalize(str(item.get('url') or ''))
        if not url or url in seen or _is_blocked(url):
            continue
        seen.add(url)
        results.append({
            'url': url,
            'title': (item.get('title') or '').strip(),
            'snippet': (item.get('content') or item.get('snippet') or '').strip()[:300],
            'engine': item.get('engine'),
        })
        if len(results) >= limit:
            break
    return results


class SearxngProvider(SearchProvider):
    """SearXNG JSON 接口。需要实例开启 `search.formats: [html, json]`。"""

    name = 'searxng'

    def __init__(self, base_url: str, *, language: str = 'zh-CN', timeout: int = 20,
                 getter=None, categories: str = 'general'):
        if not base_url:
            raise ValueError('SEARCH_URL is required for the searxng provider')
        parts = urlsplit(base_url)
        if parts.scheme not in ('http', 'https') or not parts.hostname:
            raise ValueError('SEARCH_URL must be an http(s) URL')
        self.base_url = base_url.rstrip('/')
        self.language = language
        self.timeout = timeout
        self.categories = categories
        self._get = getter or self._http_get

    def _http_get(self, url: str) -> bytes:
        request = Request(url, headers={'User-Agent': USER_AGENT, 'Accept': 'application/json'})
        try:
            with secure_open(request, timeout=self.timeout) as response:
                return response.read(4 * 1024 * 1024)
        except HTTPError as error:
            raise SearchError('http_' + str(error.code)) from None
        except (URLError, TimeoutError, OSError):
            raise SearchError('network_error') from None

    def search(self, query: str, limit: int = 10) -> List[Dict[str, Any]]:
        params = {'q': query, 'format': 'json', 'language': self.language,
                  'safesearch': '1', 'categories': self.categories}
        payload = self._get(self.base_url + '/search?' + urlencode(params))
        if payload.lstrip()[:1] == b'<':
            # SearXNG 默认只开 HTML 输出；设置 search.formats 里加 json 才会返回 JSON。
            raise SearchError('json_format_disabled')
        try:
            data = json.loads(payload)
        except ValueError:
            raise SearchError('invalid_json') from None
        if not isinstance(data, dict):
            raise SearchError('invalid_json')
        return normalize_results(data.get('results') or [], limit)


class QwenProvider(SearchProvider):
    """保底方案：用模型接口的搜索能力，只从回答正文里提取链接。"""

    name = 'qwen'
    costs_model_budget = True

    def __init__(self, gateway: Gateway, *, max_tokens: int = 800):
        self.gateway = gateway
        self.max_tokens = max_tokens

    def search(self, query: str, limit: int = 10) -> List[Dict[str, Any]]:
        prompt = query + ('\n只输出搜索结果里原文出现过的 http(s) 链接，每行一个；'
                          '不要构造或推测网址；没有就输出 NONE。')
        try:
            text = self.gateway.search(prompt, max_tokens=self.max_tokens)
        except ValueError as error:
            raise SearchError('model_request_failed') from None
        return normalize_results([{'url': url} for url in extract_urls(text, limit=limit)], limit)


def queries_for(name: str, unit: str) -> List[str]:
    """查询计划：先用 `site:` 限定校内主页平台，再放宽到全网。

    `group.pku.edu.cn` 是北大教师个人主页平台，字段覆盖度高于院系条目页；能命中就直接命中。
    """
    return [
        'site:group.pku.edu.cn "%s"' % name,
        '"%s" 北京大学 %s 个人主页' % (name, unit),
        '"%s" 北京大学 主页' % name,
    ]


def build(kind: str, *, searxng_url: Optional[str] = None, gateway: Optional[Gateway] = None,
          language: str = 'zh-CN', getter=None) -> Optional[SearchProvider]:
    kind = (kind or 'none').lower()
    if kind == 'searxng':
        return SearxngProvider(searxng_url or '', language=language, getter=getter)
    if kind == 'qwen':
        return QwenProvider(gateway) if gateway is not None else None
    if kind in ('none', 'off', ''):
        return None
    raise ValueError('unknown search provider: ' + kind)
