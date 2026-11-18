import unittest

from tools.mentor_collector.fetch import FetchError

from tools.mentor_agent import discover, pages, verify
from tools.mentor_agent.gateway import Budget


class FakeFetcher:
    def __init__(self, pages_map):
        self.pages = pages_map
        self.calls = []

    def __call__(self, url):
        self.calls.append(url)
        if url not in self.pages:
            raise FetchError('http_404')
        return {'url': url, 'body': self.pages[url].encode('utf-8'),
                'content_type': 'text/html; charset=utf-8'}


class FakeGateway:
    def __init__(self, replies):
        self.replies = list(replies)
        self.usage = []
        self.budget = Budget(10)

    def search(self, query, limit=10):
        self.budget.charge('search')
        text = self.replies.pop(0) if self.replies else 'NONE'
        return [{'url': url, 'title': '', 'snippet': ''}
                for url in ([] if text == 'NONE' else [text])]


ENTRY = ('<html><body><p>姓名：边凯归</p><p>研究方向：无线网络</p>'
         '<a href="https://net.pku.edu.cn/~bkg/">个人主页</a></body></html>')
HOME = ('<html><head><title>边凯归</title></head><body><h1>边凯归</h1>'
        '<p>北京大学计算机学院 职称：长聘副教授 研究领域：无线网络 bkg@pku.edu.cn</p></body></html>')

PERSON = {'name': '边凯归', 'unit': '计算机学院'}


class VerifyTest(unittest.TestCase):
    def test_requires_name_on_page(self):
        fetcher = FakeFetcher({'https://x.org/a': '<html><body>别人的主页</body></html>'})
        result = verify.verify_candidate('https://x.org/a', name='边凯归', unit='计算机学院',
                                         fetcher=fetcher)
        self.assertFalse(result['ok'])
        self.assertEqual(result['reason'], 'name_absent')

    def test_search_source_needs_two_evidences(self):
        page = ('<html><head><title>边凯归</title></head><body><h1>边凯归</h1>'
                '<p>计算机学院 职称：副教授 研究领域：网络</p></body></html>')
        fetcher = FakeFetcher({'https://x.org/a': page})
        result = verify.verify_candidate('https://x.org/a', name='边凯归', unit='计算机学院',
                                         fetcher=fetcher)
        self.assertTrue(result['ok'])
        self.assertIn('unit', result['evidences'])

    def test_official_link_passes_with_name_alone(self):
        page = '<html><body><h1>边凯归</h1></body></html>'
        fetcher = FakeFetcher({'https://x.org/a': page})
        result = verify.verify_candidate('https://x.org/a', name='边凯归', unit='计算机学院',
                                         fetcher=fetcher, official_link=True)
        self.assertTrue(result['ok'])

    def test_directory_page_is_rejected_as_homepage(self):
        page = ('<html><head><title>师资队伍 - 北京大学软件与微电子学院</title></head>'
                '<body><h1>师资队伍</h1><p>柳军飞 北京大学 软件与微电子学院</p></body></html>')
        fetcher = FakeFetcher({'https://ss.pku.edu.cn/sztd/index.htm': page})
        result = verify.verify_candidate('https://ss.pku.edu.cn/sztd/index.htm', name='柳军飞',
                                         unit='软件与微电子学院', fetcher=fetcher)
        self.assertFalse(result['ok'])
        self.assertEqual(result['reason'], 'directory_page')

    def test_fetch_error_is_reported_not_swallowed(self):
        result = verify.verify_candidate('https://x.org/missing', name='边凯归', unit='计算机学院',
                                         fetcher=FakeFetcher({}))
        self.assertFalse(result['ok'])
        self.assertEqual(result['reason'], 'http_404')


class DiscoverTest(unittest.TestCase):
    def test_official_link_wins_without_search(self):
        fetcher = FakeFetcher({'https://cs.pku.edu.cn/p.htm': ENTRY,
                               'https://net.pku.edu.cn/~bkg/': HOME})
        entry_page = pages.read(fetcher, 'https://cs.pku.edu.cn/p.htm')
        gateway = FakeGateway(['https://should-not-be-used.org'])
        found = discover.discover(PERSON, entry_page, fetcher=fetcher, searcher=gateway,
                                  entry_url='https://cs.pku.edu.cn/p.htm')
        self.assertEqual(found['homepage']['basis'], 'official_linked')
        self.assertEqual(found['homepage']['tier'], 'T2')
        self.assertEqual(gateway.budget.used, 0)

    def test_does_not_return_homepage_for_failed_identity(self):
        fetcher = FakeFetcher({'https://cs.pku.edu.cn/p.htm': '<html><body><h1>边凯归</h1></body></html>',
                               'https://evil.org/x': '<html><body>无关页面</body></html>'})
        entry_page = pages.read(fetcher, 'https://cs.pku.edu.cn/p.htm')
        gateway = FakeGateway(['https://evil.org/x'])
        found = discover.discover(PERSON, entry_page, fetcher=fetcher, searcher=gateway,
                                  entry_url='https://cs.pku.edu.cn/p.htm')
        self.assertIsNone(found['homepage'])
        self.assertEqual(found['candidates'][0]['reason'], 'name_absent')

    def test_search_result_is_used_when_no_official_link(self):
        fetcher = FakeFetcher({'https://cs.pku.edu.cn/p.htm': '<html><body><h1>边凯归</h1></body></html>',
                               'https://net.pku.edu.cn/~bkg/': HOME})
        entry_page = pages.read(fetcher, 'https://cs.pku.edu.cn/p.htm')
        gateway = FakeGateway(['https://net.pku.edu.cn/~bkg/'])
        found = discover.discover(PERSON, entry_page, fetcher=fetcher, searcher=gateway,
                                  entry_url='https://cs.pku.edu.cn/p.htm')
        self.assertEqual(found['homepage']['basis'], 'search_verified')
        self.assertEqual(found['homepage']['tier'], 'T3')

    def test_unreachable_official_link_falls_through_to_search(self):
        fetcher = FakeFetcher({'https://cs.pku.edu.cn/p.htm': ENTRY,
                               'https://net.pku.edu.cn/~bkg/': HOME})
        # 官网标注的主页抓不到时不能整条链路崩掉，应继续走搜索
        fetcher.pages.pop('https://net.pku.edu.cn/~bkg/')
        entry_page = pages.read(fetcher, 'https://cs.pku.edu.cn/p.htm')
        gateway = FakeGateway(['https://other.org/bkg'])
        found = discover.discover(PERSON, entry_page, fetcher=fetcher, searcher=gateway,
                                  entry_url='https://cs.pku.edu.cn/p.htm')
        self.assertIsNone(found['homepage'])
        self.assertIn('http_404', [item['error_type'] for item in found['failures']])
        self.assertEqual(found['candidates'][0]['basis'], 'official_linked')

    def test_scholar_profile_is_never_written_as_homepage(self):
        fetcher = FakeFetcher({'https://cs.pku.edu.cn/p.htm': '<html><body><h1>边凯归</h1></body></html>'})
        entry_page = pages.read(fetcher, 'https://cs.pku.edu.cn/p.htm')
        gateway = FakeGateway(['https://scholar.google.com/citations?user=x', 'NONE'])
        found = discover.discover(PERSON, entry_page, fetcher=fetcher, searcher=gateway,
                                  entry_url='https://cs.pku.edu.cn/p.htm')
        self.assertIsNone(found['homepage'])
        self.assertEqual(found['candidates'][0]['basis'], 'scholar_fallback')


if __name__ == '__main__':
    unittest.main()
