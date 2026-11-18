"""Bounded public HTTP reader with per-host robots rules and optional browser."""
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request

from .http import secure_open
from urllib.robotparser import RobotFileParser

from bs4 import BeautifulSoup


class FetchError(Exception):
    def __init__(self, status):
        self.status = status
        super().__init__(status)


class Fetcher:
    user_agent = 'PKUMentorCollector/1.0 (local research; manual review)'

    def __init__(self, *, delay=1.0, retries=1, timeout=25, opener=None, browser=None):
        self.delay, self.retries, self.timeout = delay, retries, timeout
        self.opener = opener or secure_open
        self.browser = browser
        self.robots, self.last_request = {}, {}

    def _http(self, url, delay):
        host = urlsplit(url).netloc
        wait = delay - (time.monotonic() - self.last_request.get(host, 0))
        if wait > 0:
            time.sleep(wait)
        self.last_request[host] = time.monotonic()
        request = Request(url, headers={'User-Agent': self.user_agent})
        for attempt in range(self.retries + 1):
            try:
                with self.opener(request, timeout=self.timeout) as response:
                    body = response.read(12 * 1024 * 1024 + 1)
                    if len(body) > 12 * 1024 * 1024:
                        raise FetchError('response_too_large')
                    return {'url': response.geturl(), 'body': body,
                            'content_type': response.headers.get('Content-Type', '')}
            except HTTPError as error:
                if error.code in (401, 403):
                    raise FetchError('access_denied') from None
                if error.code < 500 and error.code != 429:
                    raise FetchError('http_' + str(error.code)) from None
                status = 'http_' + str(error.code)
            except (URLError, TimeoutError, OSError):
                status = 'network_error'
            if attempt < self.retries:
                time.sleep(max(delay, attempt + 1))
        raise FetchError(status)

    def __call__(self, url, **kwargs):
        parts = urlsplit(url)
        if parts.scheme not in ('http', 'https') or not parts.hostname or parts.username or parts.password:
            raise FetchError('unsupported_url')
        origin = parts.scheme + '://' + parts.netloc
        if origin not in self.robots:
            robot = RobotFileParser()
            try:
                response = self._http(origin + '/robots.txt', self.delay)
                robot.parse(response['body'].decode('utf-8', errors='replace').splitlines())
            except FetchError as error:
                if error.status != 'http_404':
                    raise FetchError('robots_unavailable') from None
                robot.parse([])
            self.robots[origin] = robot
        robot = self.robots[origin]
        if not robot.can_fetch(self.user_agent, url):
            raise FetchError('robots_disallowed')
        delay = max(self.delay, robot.crawl_delay(self.user_agent) or 0)
        if delay > 60:
            raise FetchError('crawl_delay_requires_manual_run')
        response = self._http(url, delay)
        if 'html' in response['content_type']:
            self._check_access(response['body'])
            soup = BeautifulSoup(response['body'], 'html.parser')
            for node in soup.select('script,style'):
                node.decompose()
            if len(soup.get_text(strip=True)) < 20 and soup.select_one('#app, #root, [ng-app]'):
                if self.browser is None:
                    raise FetchError('javascript_required')
                response = self.browser(response['url'])
                self._check_access(response['body'])
        return response

    @staticmethod
    def _check_access(body):
        soup = BeautifulSoup(body, 'html.parser')
        if soup.select_one('input[type="password"]'):
            raise FetchError('login_required')
        text = soup.get_text(' ', strip=True)
        if any(term in text.lower() for term in ('protected by anubis', "making sure you're not a bot", 'making sure you are not a bot', 'verify you are human')):
            raise FetchError('access_challenge')
        if any(term in text.lower() for term in ('captcha', '访问验证', '请输入验证码', '人机验证')):
            raise FetchError('captcha')
        if any(term in text.lower() for term in ('禁止转载', '禁止抓取', '禁止爬虫', 'do not scrape', 'subscription required')):
            raise FetchError('restricted_content')


def render_browser(url):
    """Optional dependency; never used to bypass access controls."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise FetchError('playwright_not_installed') from None
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            page = browser.new_page(user_agent=Fetcher.user_agent)
            response = page.goto(url, wait_until='networkidle', timeout=25000)
            if response and response.status >= 400:
                raise FetchError('browser_http_' + str(response.status))
            return {'url': page.url, 'body': page.content().encode('utf-8'),
                    'content_type': 'text/html; charset=utf-8'}
        finally:
            browser.close()
