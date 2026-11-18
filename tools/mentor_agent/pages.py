"""页面读取与解析的最小封装，复用采集器的限速、robots 与访问障碍分类。"""

from __future__ import annotations

from typing import Any, Dict
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

from tools.mentor_collector.fetch import FetchError
from tools.mentor_collector.extract import page_text


def read(fetcher, url: str) -> Dict[str, Any]:
    """读取一个页面，返回最终地址、文本与 soup。失败时抛 FetchError。"""
    response = fetcher(url)
    body = response['body']
    content_type = response.get('content_type', '')
    if 'html' not in content_type:
        text = body.decode('utf-8', errors='replace')
        return {'url': response['url'], 'text': text, 'soup': None, 'content_type': content_type}
    soup = BeautifulSoup(body, 'html.parser')
    for node in soup.select('script,style'):
        node.decompose()
    return {
        'url': response['url'],
        'text': page_text(soup),
        'soup': soup,
        'content_type': content_type,
    }


def host(url: str) -> str:
    return urlsplit(url).netloc.lower()


def is_pku(url: str) -> bool:
    netloc = host(url)
    return netloc.endswith('pku.edu.cn') or netloc.endswith('pku.edu.cn.cn')
