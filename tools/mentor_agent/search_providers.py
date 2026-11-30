"""统一搜索接口：适配器只负责"给出候选 URL"，采信与否仍由验证层决定。

设计约束（来自 ADR-0002）：搜索结果是**线索**，不是事实。任何适配器返回的地址都要经过
本地真实抓取与身份验证才写入字段，所以接口只需要保证 url/title/snippet 三个字段。

已实现：

- `BochaProvider`：博查搜索 API，返回结构化 URL（首选，免费额度 1000 次）
- `SearxngProvider`：自建 SearXNG 的 JSON 接口（免费，但免费引擎容易被限流）
- `QwenProvider`：复用模型接口的 `enable_search`，只从回答正文里抠链接（保底，覆盖差）

新增供应商只需继承 `SearchProvider` 并实现 `search()`，然后在 `build()` 里注册。
"""

from __future__ import annotations

import json
import re
import threading
import time
from typing import Any, Dict, List, Optional, Sequence
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request

from tools.mentor_collector.http import secure_open

from .gateway import Gateway
from .search import extract_urls, normalize

USER_AGENT = 'PKUMentorAgent/1.0 (local research; manual review)'
BOCHA_ENDPOINT = 'https://api.bochaai.com/v1/web-search'

# 这些站点不是"个人主页"，但页面上常出现人名，验证层会被名字骗过去，所以在结果层就挡掉。
BLOCKED_HOSTS = (
    'baike.baidu.com', 'zhihu.com', 'zhuanlan.zhihu.com', 'weibo.com', 'douban.com',
    'linkedin.com', 'wikipedia.org', 'sohu.com', '163.com', 'sina.com.cn', 'qq.com',
    'x-mol.com', 'researchgate.net', 'scholar.google.com', 'dblp.org', 'aminer.cn',
    'letpub.com.cn', 'jobs.ac.cn', 'cnki.net', 'wanfangdata.com.cn',
    'news.pku.edu.cn', 'pku.edu.cn.xn--fiqs8s',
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
    if re.match(r'^\d+\.\d+\.\d+\.\d+', host):
        return True  # 裸 IP 不是个人主页，且常见于镜像站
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


class BochaProvider(SearchProvider):
    """博查搜索 API：返回结构化 URL，是目前最可靠的一层。

    请求体见 https://api.bochaai.com/v1/web-search；`summary` 打开时每条的 snippet 更完整，
    便于后续用姓名/单位做二次判断，但验证仍以抓取到的页面为准。
    """

    name = 'bocha'

    def __init__(self, api_key: str, *, endpoint: str = BOCHA_ENDPOINT, timeout: int = 30,
                 poster=None, min_interval: float = 0.2, concurrency: int = 4,
                 cache: Optional[Dict[str, List[Dict[str, Any]]]] = None,
                 cache_path: Optional[str] = None):
        if not api_key:
            raise ValueError('BOCHA_KEY (or SEARCH_API_KEY) is required for the bocha provider')
        self.api_key = api_key
        self.endpoint = endpoint
        self.timeout = timeout
        self._post = poster or self._http_post
        self.min_interval = min_interval
        # 付费接口支持高并发：用信号量而不是全局锁，否则整批搜索会被串行化。
        self._gate = threading.Semaphore(max(1, concurrency))
        self._cache_lock = threading.Lock()
        self._cache = cache if cache is not None else {}
        self._cache_path = cache_path
        if cache_path and not self._cache:
            try:
                with open(cache_path, encoding='utf-8') as handle:
                    self._cache = json.load(handle)
            except (OSError, ValueError):
                self._cache = {}

    def _http_post(self, payload: Dict[str, Any]) -> bytes:
        request = Request(self.endpoint, data=json.dumps(payload).encode(),
                          headers={'Authorization': 'Bearer ' + self.api_key,
                                   'Content-Type': 'application/json',
                                   'User-Agent': USER_AGENT}, method='POST')
        try:
            with secure_open(request, timeout=self.timeout) as response:
                return response.read(4 * 1024 * 1024)
        except HTTPError as error:
            raise SearchError('http_' + str(error.code)) from None
        except (URLError, TimeoutError, OSError):
            raise SearchError('network_error') from None

    def search(self, query: str, limit: int = 10) -> List[Dict[str, Any]]:
        with self._cache_lock:
            cached = self._cache.get(query)
        if cached is not None:
            return list(cached)[:limit]
        with self._gate:
            with self._cache_lock:
                cached = self._cache.get(query)
            if cached is not None:
                return list(cached)[:limit]
            if self.min_interval:
                time.sleep(self.min_interval)
            results = self._search(query, limit)
            with self._cache_lock:
                self._cache[query] = results
            self._save()
            return list(results)[:limit]

    def _save(self) -> None:
        if not self._cache_path:
            return
        try:
            import os
            import tempfile
            directory = os.path.dirname(os.path.abspath(self._cache_path)) or '.'
            handle = tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=directory, delete=False)
            json.dump(self._cache, handle, ensure_ascii=False)
            handle.close()
            os.replace(handle.name, self._cache_path)
        except OSError:
            pass

    def _search(self, query: str, limit: int) -> List[Dict[str, Any]]:
        payload = {'query': query, 'count': max(1, min(limit, 50)), 'summary': True,
                   'freshness': 'noLimit'}
        raw = self._post(payload)
        try:
            data = json.loads(raw)
        except ValueError:
            raise SearchError('invalid_json') from None
        if not isinstance(data, dict):
            raise SearchError('invalid_json')
        if data.get('code') not in (200, '200', None):
            raise SearchError('api_error_' + str(data.get('code')))
        pages = ((data.get('data') or {}).get('webPages') or {}).get('value') or []
        items = [{'url': page.get('url'), 'title': page.get('name'),
                  'content': page.get('summary') or page.get('snippet'), 'engine': 'bocha'}
                 for page in pages]
        return normalize_results(items, limit)


class SearxngProvider(SearchProvider):
    """SearXNG JSON 接口。需要实例开启 `search.formats: [html, json]`。"""

    name = 'searxng'

    def __init__(self, base_url: str, *, language: str = 'zh-CN', timeout: int = 20,
                 getter=None, categories: str = 'general', min_interval: float = 3.0,
                 cache: Optional[Dict[str, List[Dict[str, Any]]]] = None,
                 cache_path: Optional[str] = None):
        if not base_url:
            raise ValueError('SEARCH_URL is required for the searxng provider')
        parts = urlsplit(base_url)
        if parts.scheme not in ('http', 'https') or not parts.hostname:
            raise ValueError('SEARCH_URL must be an http(s) URL')
        self.base_url = base_url.rstrip('/')
        self.language = language
        self.timeout = timeout
        self.categories = categories
        self.min_interval = min_interval
        self._get = getter or self._http_get
        # 免费引擎对高频查询会直接封禁：并发固定为 1，且每次请求之间强制间隔。
        self._gate = threading.Semaphore(1)
        self._cache_lock = threading.Lock()
        self._cache = cache if cache is not None else {}
        self._cache_path = cache_path
        if cache_path and not self._cache:
            try:
                with open(cache_path, encoding='utf-8') as handle:
                    self._cache = json.load(handle)
            except (OSError, ValueError):
                self._cache = {}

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
        with self._cache_lock:
            cached = self._cache.get(query)
        if cached is not None:
            return list(cached)[:limit]
        with self._gate:
            with self._cache_lock:
                cached = self._cache.get(query)
            if cached is not None:
                return list(cached)[:limit]
            if self.min_interval:
                time.sleep(self.min_interval)
            results = self._search(query, limit)
            with self._cache_lock:
                self._cache[query] = results
            self._save()
            return list(results)[:limit]

    def _save(self) -> None:
        if not self._cache_path:
            return
        try:
            import os
            import tempfile
            directory = os.path.dirname(os.path.abspath(self._cache_path)) or '.'
            handle = tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=directory, delete=False)
            json.dump(self._cache, handle, ensure_ascii=False)
            handle.close()
            os.replace(handle.name, self._cache_path)
        except OSError:
            pass

    def _search(self, query: str, limit: int) -> List[Dict[str, Any]]:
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
        results = normalize_results(data.get('results') or [], limit)
        if not results and data.get('unresponsive_engines'):
            # 引擎被限流时返回空结果，这不是"没搜到"，必须区分开，否则会把人物误判为无资料。
            raise SearchError('engines_suspended')
        return results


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


COMPOUND_SURNAMES = (
    '欧阳', '司马', '上官', '诸葛', '东方', '皇甫', '尉迟', '公孙', '慕容', '长孙',
    '宇文', '司徒', '司空', '夏侯', '令狐', '端木', '独孤', '南宫', '西门', '百里',
    '呼延', '闻人', '澹台', '公冶', '宗政', '濮阳', '淳于', '单于', '太叔', '申屠',
)


def english_names(name: str) -> List[str]:
    """把中文名转成两种英文写法：`Given Surname` 与 `Surname Given`。

    英文主页和论文署名两种顺序都有（`Donggang Cao` vs `Wang Tengjiao`），都值得试。
    pypinyin 缺失时返回空列表，英文回退优雅关闭。
    """
    try:
        from pypinyin import lazy_pinyin
    except ImportError:
        return []
    if not name or len(name) < 2:
        return []
    surname = name[:2] if name[:2] in COMPOUND_SURNAMES else name[:1]
    given = name[len(surname):]
    syllables = lazy_pinyin(name)
    if not syllables:
        return []
    surname_pinyin = syllables[:len(surname)]
    given_pinyin = syllables[len(surname):] or surname_pinyin
    given_text = ''.join(given_pinyin).capitalize()
    surname_text = ''.join(surname_pinyin).capitalize()
    forms = ['%s %s' % (given_text, surname_text), '%s %s' % (surname_text, given_text)]
    return [form for form in dict.fromkeys(forms) if form.strip()]


def english_queries(name: str) -> List[str]:
    """英文回退查询。实测博查对引号很敏感，带引号会返回 0 条，所以不加引号。"""
    forms = english_names(name)
    if not forms:
        return []
    return ['%s Peking University' % forms[0]]


def queries_for(name: str, unit: str) -> List[str]:
    """查询计划固定两条，兼顾召回与引擎配额。

    实测（SearXNG + 360search/google cse）：`site:pku.edu.cn` 能直接命中教师主页平台
    （`faculty.pku.edu.cn` / `group.pku.edu.cn`），加单位名的通用查询召回更广。
    查询越多，免费的搜索引擎越快被限流，所以只保留这两条并按查询字符串缓存。
    """
    return [
        '"%s" 北京大学 个人主页' % name,
        'site:pku.edu.cn "%s"' % name,
    ]


def build(kind: str, *, searxng_url: Optional[str] = None, gateway: Optional[Gateway] = None,
          language: str = 'zh-CN', getter=None, api_key: Optional[str] = None,
          poster=None, cache_path: Optional[str] = None) -> Optional[SearchProvider]:
    kind = (kind or 'none').lower()
    if kind == 'bocha':
        return BochaProvider(api_key or '', poster=poster, cache_path=cache_path)
    if kind == 'searxng':
        return SearxngProvider(searxng_url or '', language=language, getter=getter)
    if kind == 'qwen':
        return QwenProvider(gateway) if gateway is not None else None
    if kind in ('none', 'off', ''):
        return None
    raise ValueError('unknown search provider: ' + kind)
