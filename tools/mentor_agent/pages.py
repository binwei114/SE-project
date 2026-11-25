"""页面读取与解析的最小封装，复用采集器的限速、robots 与访问障碍分类。"""

from __future__ import annotations

import re
from typing import Any, Dict
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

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


PORTAL_HOSTS = frozenset("""
    cs.pku.edu.cn www.cs.pku.edu.cn ele.pku.edu.cn www.ele.pku.edu.cn
    ist.pku.edu.cn www.ist.pku.edu.cn ic.pku.edu.cn www.ic.pku.edu.cn
    ss.pku.edu.cn www.ss.pku.edu.cn math.pku.edu.cn www.math.pku.edu.cn
    future.pku.edu.cn www.future.pku.edu.cn aais.pku.edu.cn www.aais.pku.edu.cn
    ai.pku.edu.cn www.ai.pku.edu.cn sai.pku.edu.cn bda.pku.edu.cn cqb.pku.edu.cn
    cls.pku.edu.cn www.cls.pku.edu.cn physics.pku.edu.cn www.phy.pku.edu.cn
    gsm.pku.edu.cn www.gsm.pku.edu.cn psy.pku.edu.cn www.psy.pku.edu.cn
    icst.pku.edu.cn www.icst.pku.edu.cn coe.pku.edu.cn chem.pku.edu.cn bio.pku.edu.cn
    sph.pku.edu.cn hstm.pku.edu.cn ceca.pku.edu.cn pkuhsc.edu.cn
    pku.edu.cn www.pku.edu.cn news.pku.edu.cn
""".split())
PERSON_PATH = re.compile(r'^/(?:teachers|people|members|users|homepage|personal)/[A-Za-z0-9_.-]+(?:/|$)')
CMS_PATH = re.compile(r'/info/\d+/\d+\.htm|/(?:szdw|szll|sztd|jsdw|rydw|kyry)/')


def host(url: str) -> str:
    return (urlsplit(url).hostname or '').rstrip('.')


def is_pku(url: str) -> bool:
    domain = host(url)
    return any(domain == suffix or domain.endswith('.' + suffix)
               for suffix in ('pku.edu.cn', 'pku.edu.cn.cn'))


def classify_url(url: str) -> str:
    domain = host(url)
    path = urlsplit(url).path
    if (not is_pku(url) or domain in ('faculty.pku.edu.cn', 'scholar.pku.edu.cn')
            or '/~' in path or PERSON_PATH.match(path)
            or (domain.endswith('.pku.edu.cn') and domain not in PORTAL_HOSTS
                and not CMS_PATH.search(path))):
        return 'personal_homepage'
    return 'official_entry'
