import io
import json
import unittest

from tools.mentor_agent import pages, papers


class FakeOpener:
    def __init__(self, payloads):
        self.payloads = payloads
        self.urls = []

    def __call__(self, request, timeout=30):
        url = request.full_url
        self.urls.append(url)
        payload = self.payloads.get(url.split('?')[0], {})
        return io.BytesIO(json.dumps(payload).encode('utf-8'))


PUBLICATION_PAGE = """
<html><body>
<h2>学术论文</h2>
<ul>
  <li><a href="/p/1">A Unified Scheduler for Edge Computing (2023)</a></li>
  <li><a href="/p/2">Understanding Container Startup Latency (2021)</a></li>
  <li><a href="/p/3">存档</a></li>
</ul>
<h2>联系方式</h2>
<ul><li><a href="/x">不是论文</a></li></ul>
</body></html>
"""


class PapersTest(unittest.TestCase):
    def test_extracts_titles_years_and_links_after_heading(self):
        page = pages.read(_static(PUBLICATION_PAGE), 'https://example.org/pub')
        items = papers.from_page(page)
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]['year'], 2023)
        self.assertEqual(items[0]['url'], 'https://example.org/p/1')

    def test_page_without_papers_heading_returns_empty(self):
        page = pages.read(_static('<html><body><h2>研究方向</h2><ul><li>系统</li></ul></body></html>'),
                          'https://example.org/a')
        self.assertEqual(papers.from_page(page), [])

    def test_venue_list_is_not_a_paper(self):
        html = ('<html><body><h2>论文</h2><ul>'
                '<li>IEEE JSAC, IEEE TMC, IEEE/ACM ToN, ACM MobiCom, IEEE INFOCOM</li>'
                '<li>系统中若干关键问题的研究（2022）</li></ul></body></html>')
        page = pages.read(_static(html), 'https://example.org/p')
        titles = [item['title'] for item in papers.from_page(page)]
        self.assertEqual(titles, ['系统中若干关键问题的研究（2022）'])

    def test_openalex_requires_institution_match(self):
        opener = FakeOpener({
            'https://api.openalex.org/authors': {'results': [
                {'id': 'https://openalex.org/A1', 'display_name': '曹东刚',
                 'last_known_institutions': [{'display_name': 'Tsinghua University'}]},
            ]},
        })
        result = papers.from_openalex('曹东刚', '计算机学院', opener=opener)
        self.assertEqual(result['papers'], [])

    def test_openalex_collects_works_for_matched_author(self):
        opener = FakeOpener({
            'https://api.openalex.org/authors': {'results': [
                {'id': 'https://openalex.org/A1', 'display_name': '曹东刚',
                 'last_known_institutions': [{'display_name': 'Peking University'}]},
            ]},
            'https://api.openalex.org/works': {'results': [
                {'title': 'Paper One', 'publication_year': 2020, 'doi': 'https://doi.org/10.1/x',
                 'primary_location': {'landing_page_url': 'https://doi.org/10.1/x'}},
            ]},
        })
        result = papers.from_openalex('曹东刚', '计算机学院', opener=opener)
        self.assertEqual(len(result['papers']), 1)
        self.assertEqual(result['papers'][0]['year'], 2020)


def _static(html):
    def fetcher(url):
        return {'url': url, 'body': html.encode('utf-8'), 'content_type': 'text/html; charset=utf-8'}
    return fetcher


if __name__ == '__main__':
    unittest.main()
