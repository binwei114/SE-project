import tempfile
import unittest
from pathlib import Path

from tools.mentor_collector.entrances import discover


class EntranceTests(unittest.TestCase):
    def test_pages_and_categories_keep_all_homepage_links_without_fetching_profiles(self):
        pages = {
            'https://unit.test/list': '<a class="person" href="/alice#bio"><b>测试甲</b></a><a class="next" href="/page2">下页</a><a class="category" href="/other">研究系列</a>',
            'https://unit.test/page2': '<a class="person" href="/bob"><b>测试乙</b></a><a class="next" href="/list">循环</a>',
            'https://unit.test/other': '<a class="person" href="/alice"><b>测试甲</b></a>',
        }
        calls = []
        def fetch(url):
            calls.append(url)
            return {'url':url,'body':pages[url].encode(),'content_type':'text/html'}
        manifest = {'sources':[{'college_id':'test','unit':'测试学院','url':'https://unit.test/list',
                    'category_path':['教研系列'],'person_selector':'a.person','name_selector':'b',
                    'pagination_selector':'a.next','category_selector':'a.category'}]}
        with tempfile.TemporaryDirectory() as directory:
            result = discover(manifest, Path(directory), fetcher=fetch)
            self.assertEqual(len(result['entries']), 2)
            self.assertEqual(result['entries'][0]['profile_urls'], ['https://unit.test/alice'])
            self.assertEqual(len(result['entries'][0]['directories']), 2)
            self.assertEqual(set(calls), set(pages))
            self.assertTrue(result['coverage'][0]['complete'])
            self.assertTrue((Path(directory)/'entrances.json').exists())

    def test_unlinked_names_are_retained_and_can_be_linked_from_another_official_category(self):
        pages={'https://unit.test/doctoral':'<a class="person">测试甲</a>',
               'https://unit.test/masters':'<a class="person" href="/alice">测试甲</a>'}
        def fetch(url):return {'url':url,'body':pages[url].encode(),'content_type':'text/html'}
        sources=[{'college_id':'test','unit':'测试学院','url':url,'category_path':[label],'person_selector':'.person'}
                 for url,label in [('https://unit.test/doctoral','博士目录'),('https://unit.test/masters','硕士目录')]]
        with tempfile.TemporaryDirectory() as directory:
            result=discover({'sources':sources},Path(directory),fetcher=fetch)
            self.assertEqual(len(result['entries']),1)
            self.assertEqual(result['entries'][0]['profile_urls'],['https://unit.test/alice'])
            self.assertEqual(len(result['entries'][0]['directories']),2)

    def test_failed_last_page_keeps_found_entries_and_does_not_claim_complete(self):
        def fetch(url):
            if url.endswith('/last'):raise OSError('unavailable')
            return {'url':url,'body':b'<a class="person" href="/alice">Alice</a><a class="next" href="/last">Next</a>','content_type':'text/html'}
        with tempfile.TemporaryDirectory() as directory:
            result=discover({'sources':[{'college_id':'test','unit':'Test','url':'https://unit.test/list',
                'category_path':[],'person_selector':'.person','pagination_selector':'.next'}]},Path(directory),fetcher=fetch)
            self.assertEqual(len(result['entries']),1)
            self.assertFalse(result['coverage'][0]['complete'])
            self.assertEqual(result['coverage'][0]['failures'][0]['url'],'https://unit.test/last')

    def test_empty_all_page_follows_explicit_letter_pages(self):
        pages={'https://unit.test/list':'<a class="letter" href="/A">A</a>',
               'https://unit.test/A':'<a class="person" href="/alice">Alice</a>'}
        def fetch(url):return {'url':url,'body':pages[url].encode(),'content_type':'text/html'}
        with tempfile.TemporaryDirectory() as directory:
            result=discover({'sources':[{'college_id':'test','unit':'Test','url':'https://unit.test/list',
                'category_path':[],'person_selector':'.person','allow_empty':True,'empty_follow_selector':'.letter'}]},Path(directory),fetcher=fetch)
            self.assertEqual(len(result['entries']),1)
            self.assertEqual(result['coverage'][0]['directory_pages'],2)

    def test_cleaned_names_share_entry_and_retain_title_evidence(self):
        html = '<a class="person" href="/one">张 超.</a><a class="person" href="/two">张超 研究员</a>'
        source = {'college_id': 'test', 'unit': '测试学院', 'url': 'https://unit.test/list',
                  'category_path': [], 'person_selector': 'a.person'}

        def fetch(url):
            return {'url': url, 'body': html.encode()}

        with tempfile.TemporaryDirectory() as directory:
            entries = discover({'sources': [source]}, directory, fetcher=fetch)['entries']
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]['name'], '张超')
        self.assertEqual(entries[0]['title_hint'], '研究员')
        self.assertEqual(entries[0]['title_hint_evidence']['snippet'], '张超 研究员')
        self.assertEqual(entries[0]['profile_urls'], ['https://unit.test/one', 'https://unit.test/two'])
