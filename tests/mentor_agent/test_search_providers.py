import json
import unittest
from urllib.parse import parse_qs, urlsplit

from tools.mentor_collector.fetch import FetchError

from tools.mentor_agent import discover, pages, search_providers
from tools.mentor_agent.gateway import Budget


class FakeGetter:
    def __init__(self, payload=None, error=None):
        self.payload = payload
        self.error = error
        self.urls = []

    def __call__(self, url):
        self.urls.append(url)
        if self.error:
            raise self.error
        return json.dumps(self.payload).encode('utf-8')


class SearxngTest(unittest.TestCase):
    def test_parses_dedupes_and_limits(self):
        getter = FakeGetter({'results': [
            {'url': 'https://group.pku.edu.cn/hy/', 'title': '黄雨', 'content': '研究员'},
            {'url': 'https://group.pku.edu.cn/hy/#x', 'title': '重复', 'content': ''},
            {'url': 'https://example.org/b', 'title': 'B', 'content': 'x'},
        ]})
        provider = search_providers.SearxngProvider('http://127.0.0.1:8080', getter=getter)
        results = provider.search('q', limit=5)
        self.assertEqual([item['url'] for item in results],
                         ['https://group.pku.edu.cn/hy/', 'https://example.org/b'])
        self.assertEqual(results[0]['title'], '黄雨')

    def test_blocked_hosts_are_dropped(self):
        getter = FakeGetter({'results': [
            {'url': 'https://baike.baidu.com/item/x', 'title': '百科'},
            {'url': 'https://scholar.google.com/citations?user=1', 'title': 'scholar'},
            {'url': 'https://cs.pku.edu.cn/x.htm', 'title': 'ok'},
        ]})
        provider = search_providers.SearxngProvider('http://127.0.0.1:8080', getter=getter)
        urls = [item['url'] for item in provider.search('q')]
        self.assertEqual(urls, ['https://cs.pku.edu.cn/x.htm'])

    def test_request_uses_json_format_and_encodes_query(self):
        getter = FakeGetter({'results': []})
        provider = search_providers.SearxngProvider('http://127.0.0.1:8080', getter=getter)
        provider.search('黄雨 北京大学')
        query = parse_qs(urlsplit(getter.urls[0]).query)
        self.assertEqual(query['format'], ['json'])
        self.assertEqual(query['q'], ['黄雨 北京大学'])

    def test_invalid_json_raises_search_error(self):
        provider = search_providers.SearxngProvider(
            'http://127.0.0.1:8080', getter=lambda url: b'{not json')
        with self.assertRaises(search_providers.SearchError) as context:
            provider.search('q')
        self.assertEqual(context.exception.status, 'invalid_json')

    def test_html_response_points_at_json_setting(self):
        provider = search_providers.SearxngProvider(
            'http://127.0.0.1:8080', getter=lambda url: b'<!doctype html><html></html>')
        with self.assertRaises(search_providers.SearchError) as context:
            provider.search('q')
        self.assertEqual(context.exception.status, 'json_format_disabled')

    def test_transport_error_raises_search_error(self):
        provider = search_providers.SearxngProvider(
            'http://127.0.0.1:8080',
            getter=FakeGetter(error=search_providers.SearchError('http_500')))
        with self.assertRaises(search_providers.SearchError):
            provider.search('q')

    def test_missing_url_rejected_at_construction(self):
        with self.assertRaises(ValueError):
            search_providers.SearxngProvider('')


class FakeGateway:
    def __init__(self, text):
        self.text = text
        self.budget = Budget(10)
        self.usage = []

    def search(self, query, max_tokens=800):
        self.budget.charge('search')
        return self.text


class QwenProviderTest(unittest.TestCase):
    def test_extracts_urls_from_answer_text(self):
        provider = search_providers.QwenProvider(FakeGateway('主页 https://net.pku.edu.cn/~bkg/'))
        results = provider.search('q')
        self.assertEqual([item['url'] for item in results], ['https://net.pku.edu.cn/~bkg/'])

    def test_none_answer_yields_no_results(self):
        provider = search_providers.QwenProvider(FakeGateway('NONE'))
        self.assertEqual(provider.search('q'), [])


class QueryPlanTest(unittest.TestCase):
    def test_site_query_comes_first(self):
        queries = search_providers.queries_for('黄雨', '软件与微电子学院')
        self.assertTrue(queries[0].startswith('site:group.pku.edu.cn'))
        self.assertIn('黄雨', queries[0])

    def test_queries_include_name_and_unit(self):
        queries = search_providers.queries_for('黄雨', '软件与微电子学院')
        self.assertTrue(any('软件与微电子学院' in q for q in queries))


class FakeSearcher:
    def __init__(self, mapping):
        self.mapping = mapping
        self.calls = []

    def search(self, query, limit=10):
        self.calls.append(query)
        for prefix, results in self.mapping.items():
            if query.startswith(prefix):
                return results
        return []


class FakeFetcher:
    def __init__(self, pages_map):
        self.pages = pages_map

    def __call__(self, url):
        if url not in self.pages:
            raise FetchError('http_404')
        return {'url': url, 'body': self.pages[url].encode('utf-8'),
                'content_type': 'text/html; charset=utf-8'}


class DiscoveryWithSearcherTest(unittest.TestCase):
    def test_verified_search_result_becomes_homepage(self):
        entry = '<html><body><h1>黄雨</h1><p>软件与微电子学院</p></body></html>'
        home = '<html><body><h1>黄雨</h1><p>北京大学 软件与微电子学院 hy@pku.edu.cn</p></body></html>'
        fetcher = FakeFetcher({'https://ss.pku.edu.cn/a.htm': entry,
                               'http://group.pku.edu.cn/hy/': home})
        entry_page = pages.read(fetcher, 'https://ss.pku.edu.cn/a.htm')
        searcher = FakeSearcher({'site:group.pku.edu.cn':
                                 [{'url': 'http://group.pku.edu.cn/hy/', 'title': '', 'snippet': ''}]})
        found = discover.discover({'name': '黄雨', 'unit': '软件与微电子学院'},
                                  entry_page, fetcher=fetcher, searcher=searcher,
                                  entry_url='https://ss.pku.edu.cn/a.htm')
        self.assertEqual(found['homepage']['basis'], 'search_verified')
        self.assertEqual(found['homepage']['tier'], 'T3')

    def test_search_failure_is_recorded_not_fatal(self):
        class Broken:
            def search(self, query, limit=10):
                raise search_providers.SearchError('http_500')

        found = discover.discover({'name': '黄雨', 'unit': '软件与微电子学院'},
                                  None, fetcher=FakeFetcher({}), searcher=Broken(),
                                  entry_url=None)
        self.assertIsNone(found['homepage'])
        self.assertIn('search_http_500', [item['error_type'] for item in found['failures']])


if __name__ == '__main__':
    unittest.main()
