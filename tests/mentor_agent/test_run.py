import json
import os
import tempfile
import unittest

from tools.mentor_collector.fetch import FetchError

from tools.mentor_agent import merge, result as result_mod
from tools.mentor_agent.gateway import Budget, BudgetExhausted
from tools.mentor_agent.run import run_batch

ENTRY = """
<html><body>
<h1>曹东刚</h1>
<p>职称：研究员</p>
<p>研究方向：系统软件</p>
<p>电子邮件：caodg@pku.edu.cn</p>
<p>办公电话：86-10-62757670</p>
</body></html>
"""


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


class ExhaustedGateway:
    def __init__(self):
        self.budget = Budget(1)
        self.budget.used = 1
        self.usage = []

    def recognize(self, *args, **kwargs):
        raise BudgetExhausted('image_ocr')


def exhausted_searcher(gateway):
    class Searcher:
        def search(self, query, limit=10):
            gateway.budget.charge('search')
            return []
    return Searcher()


def manifest(*people):
    return {'scope': 'test', 'people': list(people)}


def person(sample_id, name, url, unit='计算机学院'):
    return {'sample_id': sample_id, 'entrance_id': sample_id, 'name': name,
            'college_id': 'computer', 'unit': unit, 'entry_urls': [url], 'directories': []}


class BatchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.output = os.path.join(self.tmp.name, 'batch')

    def tearDown(self):
        self.tmp.cleanup()

    def test_extracts_fields_with_evidence_and_writes_report(self):
        fetcher = FakeFetcher({'https://cs.pku.edu.cn/a.htm': ENTRY})
        index = run_batch(manifest(person('computer/曹东刚', '曹东刚', 'https://cs.pku.edu.cn/a.htm')),
                          self.output, fetcher=fetcher, make_gateway=None, openalex=False, workers=1)
        stored = result_mod.load(os.path.join(self.output, 'people', 'computer__曹东刚.json'))
        self.assertEqual(stored['title']['value'], '研究员')
        self.assertEqual(stored['email']['value'], 'caodg@pku.edu.cn')
        self.assertTrue(stored['email']['evidence'])
        self.assertEqual(stored['paper_scope'], None)
        self.assertEqual(result_mod.validate(stored), [])
        self.assertEqual(index['status_counts'], {'done': 1})
        self.assertTrue(os.path.exists(os.path.join(self.output, 'report.md')))
        self.assertTrue(os.path.exists(os.path.join(self.output, 'acceptance.json')))

    def test_resume_does_not_refetch_finished_people(self):
        fetcher = FakeFetcher({'https://cs.pku.edu.cn/a.htm': ENTRY})
        batch = manifest(person('computer/曹东刚', '曹东刚', 'https://cs.pku.edu.cn/a.htm'))
        run_batch(batch, self.output, fetcher=fetcher, make_gateway=None, openalex=False, workers=1)
        first = len(fetcher.calls)
        run_batch(batch, self.output, fetcher=fetcher, make_gateway=None, openalex=False, workers=1)
        self.assertEqual(len(fetcher.calls), first)

    def test_budget_exhaustion_marks_manual(self):
        fetcher = FakeFetcher({'https://cs.pku.edu.cn/a.htm': ENTRY})
        index = run_batch(manifest(person('computer/曹东刚', '曹东刚', 'https://cs.pku.edu.cn/a.htm')),
                          self.output, fetcher=fetcher, make_gateway=ExhaustedGateway,
                          make_searcher=exhausted_searcher, openalex=False, workers=1)
        stored = result_mod.load(os.path.join(self.output, 'people', 'computer__曹东刚.json'))
        types = [item['error_type'] for item in stored['failures']]
        self.assertIn('budget_exhausted', types)
        self.assertEqual(stored['status'], 'manual')
        self.assertEqual(index['status_counts'], {'manual': 1})

    def test_rejected_gate_skips_enrichment(self):
        html = '<html><body><h1>某人</h1><p>研究方向：宋代文学</p></body></html>'
        fetcher = FakeFetcher({'https://cs.pku.edu.cn/b.htm': html})
        index = run_batch(manifest(person('computer/某人', '某人', 'https://cs.pku.edu.cn/b.htm')),
                          self.output, fetcher=fetcher, make_gateway=None, openalex=False, workers=1)
        stored = result_mod.load(os.path.join(self.output, 'people', 'computer__某人.json'))
        self.assertEqual(stored['status'], 'skipped')
        self.assertEqual(index['status_counts'], {'skipped': 1})


class MergeTest(unittest.TestCase):
    def test_merges_same_name_with_shared_homepage(self):
        a = {'sample_id': 'computer/a', 'name': '王腾蛟',
             'homepage': {'url': 'https://x.org/w'}, 'email': {'value': None}}
        b = {'sample_id': 'inter/a', 'name': '王腾蛟',
             'homepage': {'url': 'https://x.org/w'}, 'email': {'value': None}}
        result = merge.merge([a, b])
        self.assertEqual(result['natural_count'], 1)
        self.assertEqual(result['duplicate_groups'], [['computer/a', 'inter/a']])

    def test_same_name_without_shared_link_is_not_merged(self):
        a = {'sample_id': 'computer/a', 'name': '王腾蛟',
             'homepage': {'url': 'https://x.org/1'}, 'email': {'value': None}}
        b = {'sample_id': 'inter/b', 'name': '王腾蛟',
             'homepage': {'url': 'https://x.org/2'}, 'email': {'value': None}}
        result = merge.merge([a, b])
        self.assertEqual(result['natural_count'], 2)


if __name__ == '__main__':
    unittest.main()


class RetrySelectionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.output = os.path.join(self.tmp.name, 'batch')

    def tearDown(self):
        self.tmp.cleanup()

    def _run(self, **kwargs):
        fetcher = FakeFetcher({'https://cs.pku.edu.cn/a.htm': '<html><body><h1>曹东刚</h1>'
                                                             '<title>曹东刚</title></body></html>'})
        batch = manifest(person('computer/曹东刚', '曹东刚', 'https://cs.pku.edu.cn/a.htm'))
        run_batch(batch, self.output, fetcher=fetcher, make_gateway=None, openalex=False,
                  workers=1, **kwargs)
        return len(fetcher.calls)

    def test_retry_network_reprocesses_only_network_failures(self):
        self._run()
        stored_path = os.path.join(self.output, 'people', 'computer__曹东刚.json')
        stored = result_mod.load(stored_path)
        stored['failures'] = [{'url': None, 'error_type': 'robots_unavailable',
                               'action': 'manual_review'}]
        stored['status'] = 'done'
        result_mod.save(stored, stored_path)
        self._run(retry_network=True)
        after = result_mod.load(stored_path)
        self.assertNotIn('robots_unavailable', [f['error_type'] for f in after['failures']])

    def test_retry_network_skips_clean_records(self):
        self._run()
        calls = self._run(retry_network=True)
        self.assertEqual(calls, 0)


class EmailPickingTest(unittest.TestCase):
    def test_generic_footer_mailbox_is_skipped(self):
        from tools.mentor_agent import fields
        text = '黄雨 研究员 电子邮箱：hy@pku.edu.cn 版权所有 webmaster@pku.edu.cn'
        value, _ = fields.find_email(text)
        self.assertEqual(value, 'hy@pku.edu.cn')

    def test_only_generic_mailbox_yields_nothing(self):
        from tools.mentor_agent import fields
        self.assertEqual(fields.find_email('请联系 webmaster@pku.edu.cn')[0], None)
