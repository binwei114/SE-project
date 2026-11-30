"""页面读取的访问阶梯：静态请求 → 渲染取 DOM → 正文截图交多模态识别。

阶梯只在"正文读不出来"时逐级升级，每次升级都记录原因。截图只截正文容器，不截全页，
避免把导航与页脚噪声读进字段抽取。
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from tools.mentor_collector.fetch import FetchError, render_browser

from . import pages

CONTENT_SELECTORS = ('main', 'article', '#content', '.content', '.wp_articlecontent', 'body')
MIN_TEXT = 20


def screenshot(url: str, selector: Optional[str] = None) -> bytes:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={'width': 1280, 'height': 1600})
            page.goto(url, wait_until='networkidle', timeout=25000)
            element = page.query_selector(selector) if selector else None
            if element is not None:
                return element.screenshot()
            box = page.evaluate(
                "() => {const m=document.querySelector('main,article,#content,.content')||document.body;"
                "const r=m.getBoundingClientRect();"
                "return {x:r.x,y:r.y,width:r.width,height:Math.min(r.height, 3000)};}")
            return page.screenshot(clip=box, full_page=False)
        finally:
            browser.close()


def deep_read(url: str, *, fetcher, gateway=None, renderer=None, ocr=None,
              max_text_only: bool = False) -> Dict[str, Any]:
    """按阶梯读取一个页面；返回 {'url','text','soup','basis','ocr_text'}。

    `basis` 记录最终靠哪一级拿到内容：`static`、`render` 或 `screenshot`。
    """
    result = {'url': url, 'text': '', 'soup': None, 'basis': 'static', 'ocr_text': None}
    try:
        page = pages.read(fetcher, url)
        result.update(url=page['url'], text=page['text'], soup=page['soup'])
    except FetchError as error:
        if error.status != 'javascript_required':
            raise
        result['basis'] = 'render'

    if result['text'].strip() and len(result['text'].strip()) >= MIN_TEXT:
        return result

    if not max_text_only:
        content = _render_text(url, renderer or render_browser)
        if content:
            result.update(text=content[0], soup=content[1], basis='render')
            if len(result['text'].strip()) >= MIN_TEXT:
                return result

        if gateway is not None:
            try:
                image = (ocr or screenshot)(url)
                recognized = gateway.recognize(image, 'image/png', context='页面正文截图')
                if not recognized.get('uncertain') and recognized.get('text'):
                    result.update(ocr_text=recognized['text'], basis='screenshot')
                    result['text'] = result['text'] + '\n' + recognized['text']
            except Exception:
                result['ocr_error'] = True
    return result


def _render_text(url: str, renderer):
    try:
        response = renderer(url)
    except FetchError:
        return None
    from bs4 import BeautifulSoup
    from tools.mentor_collector.extract import page_text
    soup = BeautifulSoup(response['body'], 'html.parser')
    for node in soup.select('script,style'):
        node.decompose()
    return page_text(soup), soup
