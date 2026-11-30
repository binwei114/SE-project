import io
import unittest
from urllib.error import HTTPError

from tools.mentor_collector.fetch import Fetcher, FetchError


class Response(io.BytesIO):
    def __init__(self, url, body, content_type='text/html; charset=utf-8'):
        super().__init__(body)
        self.url = url
        self.headers = {'Content-Type': content_type}
    def geturl(self):
        return self.url


class TransportTests(unittest.TestCase):
    def test_respects_robots_and_reports_access_barriers_with_bounded_retries(self):
        calls = []
        def open_url(request, timeout):
            url = request.full_url
            calls.append(url)
            if url.endswith('/robots.txt'):
                return Response(url, b'User-agent: *\nDisallow: /private\n')
            if url.endswith('/error'):
                raise HTTPError(url, 503, 'temporary', {}, None)
            if url.endswith('/login'):
                return Response(url, b'<form><input type="password"></form>')
            return Response(url, b'<h1>ok</h1>')
        fetch = Fetcher(opener=open_url, delay=0, retries=1)
        self.assertIn(b'ok', fetch('https://unit.test/ok')['body'])
        for path, status in [('private', 'robots_disallowed'), ('login', 'login_required'), ('error', 'http_503')]:
            with self.subTest(path=path):
                with self.assertRaises(FetchError) as caught:
                    fetch('https://unit.test/' + path)
                self.assertEqual(caught.exception.status, status)
        self.assertNotIn('https://unit.test/private', calls)
        self.assertEqual(calls.count('https://unit.test/error'), 2)

    def test_dynamic_fallback_uses_browser_only_for_empty_app_shell(self):
        rendered = []
        def opener(request, timeout):
            return Response(request.full_url, b'' if request.full_url.endswith('robots.txt') else b'<div id="app"></div><script src="bundle.js"></script>')
        def browser(url):
            rendered.append(url)
            return {'url': url, 'body': b'<h1>Rendered</h1>', 'content_type': 'text/html'}
        fetch = Fetcher(opener=opener, delay=0, browser=browser)
        self.assertIn(b'Rendered', fetch('https://unit.test/app')['body'])
        self.assertEqual(rendered, ['https://unit.test/app'])

    def test_bot_challenge_is_not_treated_as_a_publication_page(self):
        def opener(request, timeout):
            body = b'' if request.full_url.endswith('robots.txt') else b'<html><title>Making sure you are not a bot!</title><body>Protected by Anubis</body></html>'
            return Response(request.full_url, body)
        with self.assertRaises(FetchError) as caught:
            Fetcher(opener=opener, delay=0)('https://index.test/author')
        self.assertEqual(caught.exception.status, 'access_challenge')
