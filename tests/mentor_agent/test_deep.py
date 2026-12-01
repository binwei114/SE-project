import unittest

from tools.mentor_collector.fetch import FetchError

from tools.mentor_agent import deep


class FakeFetcher:
    def __init__(self, payload=None, error=None):
        self.payload = payload
        self.error = error

    def __call__(self, url):
        if self.error:
            raise FetchError(self.error)
        return {'url': url, 'body': self.payload.encode('utf-8'),
                'content_type': 'text/html; charset=utf-8'}


class FakeGateway:
    def __init__(self, text='截图里的正文内容足够长'):
        self.text = text
        self.calls = 0

    def recognize(self, image=None, mime='image/png', context=''):
        self.calls += 1
        return {'text': self.text, 'uncertain': False}


def renderer(html):
    def call(url):
        return {'url': url, 'body': html.encode('utf-8'), 'content_type': 'text/html; charset=utf-8'}
    return call


def ocr(url):
    return b'fake-png'


class DeepReadTest(unittest.TestCase):
    def test_static_page_is_not_escalated(self):
        fetcher = FakeFetcher('<html><body><p>这是一段足够长的静态正文，超过二十个字符。</p></body></html>')
        gateway = FakeGateway()
        result = deep.deep_read('https://x.org/a', fetcher=fetcher, gateway=gateway,
                                renderer=renderer('<html><body>不该用到</body></html>'), ocr=ocr)
        self.assertEqual(result['basis'], 'static')
        self.assertEqual(gateway.calls, 0)

    def test_javascript_shell_escalates_to_render(self):
        fetcher = FakeFetcher(error='javascript_required')
        result = deep.deep_read('https://x.org/a', fetcher=fetcher,
                                renderer=renderer('<html><body><div id="root">渲染后的正文超过二十个字符，可以抽取。</div></body></html>'),
                                ocr=ocr)
        self.assertEqual(result['basis'], 'render')
        self.assertIn('渲染后的正文', result['text'])

    def test_empty_render_escalates_to_screenshot_ocr(self):
        fetcher = FakeFetcher(error='javascript_required')
        gateway = FakeGateway('截图识别出的正文')
        result = deep.deep_read('https://x.org/a', fetcher=fetcher, gateway=gateway,
                                renderer=renderer('<html><body></body></html>'), ocr=ocr)
        self.assertEqual(result['basis'], 'screenshot')
        self.assertEqual(result['ocr_text'], '截图识别出的正文')
        self.assertEqual(gateway.calls, 1)

    def test_without_gateway_stops_at_render(self):
        fetcher = FakeFetcher(error='javascript_required')
        result = deep.deep_read('https://x.org/a', fetcher=fetcher,
                                renderer=renderer('<html><body></body></html>'), ocr=ocr)
        self.assertEqual(result['basis'], 'render')
        self.assertIsNone(result['ocr_text'])

    def test_non_javascript_errors_are_not_escalated(self):
        fetcher = FakeFetcher(error='captcha')
        with self.assertRaises(FetchError):
            deep.deep_read('https://x.org/a', fetcher=fetcher, renderer=renderer(''), ocr=ocr)


if __name__ == '__main__':
    unittest.main()
