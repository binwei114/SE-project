import json
import tempfile
import unittest
from pathlib import Path

from tools.mentor_collector import collect
from tools.mentor_collector.model import ModelClient


class SummarizationTests(unittest.TestCase):
    def test_model_organizes_unlabelled_body_into_evidenced_fields(self):
        pages = {
            'https://unit.test/alice': '<h1>测试甲</h1><p>研究领域：计算机网络</p><h2>主要研究方向</h2><p>无线网络、移动计算</p><h2>科研经历</h2><p>在测试学院开展网络系统研究。</p>',
        }
        seen = []
        def sender(url, payload, headers):
            seen.append(payload)
            return {'choices': [{'message': {'content': json.dumps({'claims': [
                {'field': 'description', 'value': '从事无线网络、移动计算和网络系统研究。',
                 'source_url': 'https://unit.test/alice', 'quote': '无线网络、移动计算'},
                {'field': 'research_directions', 'value': '无线网络',
                 'source_url': 'https://unit.test/alice', 'quote': '无线网络、移动计算'},
                {'field': 'research_directions', 'value': '移动计算',
                 'source_url': 'https://unit.test/alice', 'quote': '无线网络、移动计算'}
            ], 'papers': []}, ensure_ascii=False)}}], 'usage': {'total_tokens': 80}}
        model = ModelClient(api_key='synthetic-secret', base_url='https://model.test/v1', sender=sender)
        def fetch(url, **kwargs):
            return {'url': url, 'body': pages[url].encode(), 'content_type': 'text/html'}
        with tempfile.TemporaryDirectory() as directory:
            result = collect({'sources': [{'url': 'https://unit.test/alice', 'type': 'profile', 'unit': '测试学院', 'category_path': []}]},
                             directory, collector='测试', fetcher=fetch, model=model, summarize=True)
            person = result['people'][0]
            self.assertIn('无线网络', person['research_directions'])
            self.assertIn('计算机网络', person['research_directions'])
            self.assertTrue(person['description'])
            self.assertEqual(person['description_kind'], 'model_summary')
            self.assertEqual(person['evidence']['description'][0]['snippet'], '无线网络、移动计算')
            self.assertEqual(person['evidence']['description'][0]['method'], 'model_summary')
            self.assertIn('主要研究方向', str(seen))
            self.assertEqual(result['model_usage'][0]['task'], 'profile_summary')
            self.assertNotIn('synthetic-secret', (Path(directory) / 'candidates.json').read_text())

    def test_untraceable_claims_guessed_email_and_fabricated_papers_are_rejected(self):
        def sender(url, payload, headers):
            claims = [
                {'field': 'description', 'value': '擅长量子计算。', 'source_url': 'https://unit.test/alice', 'quote': '量子计算专家'},
                {'field': 'topics', 'value': '网络系统', 'source_url': 'https://unread.test/page', 'quote': '网络系统'},
                {'field': 'email', 'value': 'alice@example.test', 'source_url': 'https://unit.test/alice', 'quote': 'alice example.test'},
            ]
            return {'choices': [{'message': {'content': json.dumps({'claims': claims, 'papers': [
                {'title': 'Fabricated Paper', 'year': 2026, 'url': 'https://unread.test/paper',
                 'source_url': 'https://unit.test/alice', 'quote': 'IEEE JSAC, ACM MobiCom'}
            ]})}}]}
        model = ModelClient(api_key='test', base_url='https://model.test/v1', sender=sender)
        def fetch(url, **kwargs):
            return {'url': url, 'body': '<h1>测试甲</h1><p>研究方向：网络系统</p><p>alice example.test</p><p>IEEE JSAC, ACM MobiCom</p>'.encode(), 'content_type': 'text/html'}
        with tempfile.TemporaryDirectory() as directory:
            result = collect({'sources': [{'url': 'https://unit.test/alice', 'type': 'profile', 'unit': '测试学院', 'category_path': []}]},
                             directory, collector='测试', fetcher=fetch, model=model, summarize=True)
            person = result['people'][0]
            self.assertIsNone(person['description'])
            self.assertIsNone(person['email'])
            self.assertEqual(person['topics'], [])
            self.assertEqual(person['papers'], [])
            self.assertEqual(len(person['summary_rejections']), 4)

    def test_failed_summary_keeps_raw_extraction_and_previous_supported_summary(self):
        payload = {'claims': [{'field': 'description', 'value': '研究网络系统。', 'source_url': 'https://unit.test/alice', 'quote': '研究网络系统。'}], 'papers': []}
        def sender(url, body, headers):
            return {'choices': [{'message': {'content': json.dumps(payload)}}]}
        def failed_sender(url, body, headers):
            raise OSError('provider failed synthetic-secret')
        def fetch(url, **kwargs):
            return {'url': url, 'body': '<h1>测试甲</h1><p>研究方向：计算机网络</p><p>研究网络系统。</p>'.encode(), 'content_type': 'text/html'}
        manifest = {'sources': [{'url': 'https://unit.test/alice', 'type': 'profile', 'unit': '测试学院', 'category_path': []}]}
        with tempfile.TemporaryDirectory() as directory:
            first = collect(manifest, directory, collector='测试', fetcher=fetch, summarize=True,
                            model=ModelClient(api_key='test', base_url='https://model.test/v1', sender=sender))
            previous = Path(directory) / 'previous.json'
            previous.write_text(json.dumps(first))
            result = collect(manifest, directory, collector='测试', fetcher=fetch, previous=previous, summarize=True,
                             model=ModelClient(api_key='test', base_url='https://model.test/v1', model='new-model', sender=failed_sender))
            self.assertEqual(result['people'][0]['description'], '研究网络系统。')
            self.assertEqual(result['people'][0]['description_kind'], 'model_summary')
            self.assertTrue(any(f['status'] == 'summary_failed' for f in result['failures']))
            self.assertNotIn('synthetic-secret', (Path(directory) / 'candidates.json').read_text())

    def test_explicit_supplementary_person_page_is_used_as_a_separate_source(self):
        def sender(url, body, headers):
            self.assertIn('Test Institute', str(body))
            return {'choices': [{'message': {'content': json.dumps({'claims': [
                {'field': 'description', 'value': '从事分布式系统研究。', 'source_url': 'https://unit.test/alice-en', 'quote': 'Test Institute. Research: distributed systems.'}
            ], 'papers': []})}}]}
        def fetch(url, **kwargs):
            text = '<h1>测试甲</h1><p>研究领域：系统软件</p>' if url.endswith('/alice') else '<main>Test Institute. Research: distributed systems.</main>'
            return {'url': url, 'body': text.encode(), 'content_type': 'text/html'}
        manifest = {'sources': [{'url': 'https://unit.test/alice', 'type': 'profile', 'unit': '测试学院', 'category_path': [],
                                'supplementary_sources': [{'url': 'https://unit.test/alice-en', 'content_selector': 'main', 'reason': 'maintainer_verified_search_result'}]}]}
        with tempfile.TemporaryDirectory() as directory:
            result = collect(manifest, directory, collector='测试', fetcher=fetch, summarize=True,
                             model=ModelClient(api_key='test', base_url='https://model.test/v1', sender=sender))
            person = result['people'][0]
            self.assertEqual(person['description'], '从事分布式系统研究。')
            self.assertEqual(person['evidence']['description'][0]['url'], 'https://unit.test/alice-en')
            self.assertTrue((Path(directory) / person['evidence']['description'][0]['artifact']).exists())
            self.assertIn('https://unit.test/alice-en', person['supplementary_sources'])
            self.assertNotIn('https://unit.test/alice-en', person['identity_urls'])

    def test_unchanged_sources_reuse_summary_across_runs_without_extra_api_calls(self):
        calls = []
        def sender(url, body, headers):
            calls.append(body)
            return {'choices': [{'message': {'content': json.dumps({'claims': [
                {'field': 'description', 'value': '研究网络系统。', 'source_url': 'https://unit.test/alice', 'quote': '研究网络系统。'}
            ], 'papers': []})}}]}
        def fetch(url, **kwargs):
            return {'url': url, 'body': '<h1>测试甲</h1><p>研究网络系统。</p>'.encode(), 'content_type': 'text/html'}
        manifest = {'sources': [{'url': 'https://unit.test/alice', 'type': 'profile', 'unit': '测试学院', 'category_path': []}]}
        with tempfile.TemporaryDirectory() as directory:
            first = collect(manifest, directory, collector='测试', fetcher=fetch, summarize=True,
                            model=ModelClient(api_key='test', base_url='https://model.test/v1', sender=sender))
            previous = Path(directory) / 'previous.json'
            previous.write_text(json.dumps(first))
            result = collect(manifest, directory, collector='测试', fetcher=fetch, previous=previous, summarize=True,
                             model=ModelClient(api_key='test', base_url='https://model.test/v1', sender=sender))
            self.assertEqual(len(calls), 1)
            self.assertEqual(result['changes'], [])
            self.assertEqual(result['model_usage'], [])

    def test_named_paper_keeps_missing_link_and_report_cites_source(self):
        def sender(url, body, headers):
            return {'choices': [{'message': {'content': json.dumps({'claims': [], 'papers': [
                {'title': 'Test Network Protocol', 'year': 2025, 'url': None,
                 'source_url': 'https://unit.test/alice', 'quote': 'Test Network Protocol (2025)'}
            ]})}}]}
        def fetch(url, **kwargs):
            return {'url': url, 'body': '<h1>测试甲</h1><h2>代表作</h2><p>Test Network Protocol (2025)</p>'.encode(), 'content_type': 'text/html'}
        with tempfile.TemporaryDirectory() as directory:
            result = collect({'sources': [{'url': 'https://unit.test/alice', 'type': 'profile', 'unit': '测试学院', 'category_path': []}]},
                             directory, collector='测试', fetcher=fetch, summarize=True,
                             model=ModelClient(api_key='test', base_url='https://model.test/v1', sender=sender))
            self.assertIsNone(result['people'][0]['papers'][0]['url'])
            report = (Path(directory) / 'report.md').read_text()
            self.assertIn('Test Network Protocol', report)
            self.assertNotIn('](None)', report)

    def test_rejected_summary_can_use_supported_model_directions_as_a_short_summary(self):
        def sender(url, body, headers):
            return {'choices': [{'message': {'content': json.dumps({'claims': [
                {'field': 'description', 'value': '研究无线网络和移动计算。', 'source_url': 'https://unit.test/alice', 'quote': '不连续的伪引用'},
                {'field': 'research_directions', 'value': '无线网络', 'source_url': 'https://unit.test/alice', 'quote': '无线网络、移动计算'},
                {'field': 'research_directions', 'value': '移动计算', 'source_url': 'https://unit.test/alice', 'quote': '无线网络、移动计算'}
            ], 'papers': []})}}]}
        def fetch(url, **kwargs):
            return {'url': url, 'body': '<h1>测试甲</h1><h2>主要研究方向</h2><p>无线网络、移动计算</p>'.encode(), 'content_type': 'text/html'}
        with tempfile.TemporaryDirectory() as directory:
            result = collect({'sources': [{'url': 'https://unit.test/alice', 'type': 'profile', 'unit': '测试学院', 'category_path': []}]},
                             directory, collector='测试', fetcher=fetch, summarize=True,
                             model=ModelClient(api_key='test', base_url='https://model.test/v1', sender=sender))
            person = result['people'][0]
            self.assertIn('无线网络', person['description'])
            self.assertIn('移动计算', person['description'])
            self.assertEqual(person['evidence']['description'][0]['snippet'], '无线网络、移动计算')
            self.assertEqual(person['description_kind'], 'model_summary')
            self.assertEqual(len(person['summary_rejections']), 1)

    def test_research_topic_can_be_inferred_from_attributed_publication_with_evidence(self):
        def sender(url, body, headers):
            return {'choices': [{'message': {'content': json.dumps({'claims': [
                {'field': 'topics', 'value': '跨帧视觉 Token 缓存：根据视角变化复用计算并降低导航模型推理成本。',
                 'basis': 'publication_inference', 'source_url': 'https://unit.test/paper',
                 'quote': 'Alice proposes view-aligned token caching for navigation models.'}
            ], 'papers': []})}}]}
        def fetch(url, **kwargs):
            text = '<h1>测试甲</h1><p>研究领域：系统软件</p>' if url.endswith('/alice') else '<main>Alice proposes view-aligned token caching for navigation models.</main>'
            return {'url': url, 'body': text.encode(), 'content_type': 'text/html'}
        manifest = {'sources': [{'url': 'https://unit.test/alice', 'type': 'profile', 'unit': '测试学院', 'category_path': [],
                     'supplementary_sources': [{'url': 'https://unit.test/paper', 'content_selector': 'main', 'kind': 'publication', 'reason': 'author identity matched'}]}]}
        with tempfile.TemporaryDirectory() as directory:
            result = collect(manifest, directory, collector='测试', fetcher=fetch, summarize=True,
                             model=ModelClient(api_key='test', base_url='https://model.test/v1', sender=sender))
            person = result['people'][0]
            self.assertIn('跨帧视觉 Token 缓存', person['topics'][0])
            self.assertEqual(person['evidence']['topics'][0]['basis'], 'publication_inference')
            self.assertEqual(person['evidence']['topics'][0]['url'], 'https://unit.test/paper')
            self.assertEqual(person['paper_scope'], 'homepage_and_selected_publication_sources')
            self.assertEqual(person['admissions'], [])

    def test_topic_uses_source_paragraph_ids_instead_of_model_written_quotes(self):
        def sender(url, body, headers):
            docs = json.loads(body['messages'][0]['content'][0]['text'].split('\n资料：', 1)[1])
            paper = next(d for d in docs if d['url'] == 'https://unit.test/paper')
            paragraph = next(p for p in paper['paragraphs'] if 'token caching' in p['text'])
            return {'choices': [{'message': {'content': json.dumps({'claims': [
                {'field': 'topics', 'value': '导航模型计算复用：通过跨帧 Token 缓存降低推理成本。',
                 'source_url': paper['url'], 'basis': 'publication_inference', 'evidence_ids': [paragraph['id']]}
            ], 'papers': []})}}]}
        def fetch(url, **kwargs):
            text = '<h1>测试甲</h1>' if url.endswith('/alice') else '<main><p>Alice proposes token caching for navigation models.</p></main>'
            return {'url': url, 'body': text.encode(), 'content_type': 'text/html'}
        manifest = {'sources': [{'url': 'https://unit.test/alice', 'type': 'profile', 'unit': '测试学院', 'category_path': [],
                     'supplementary_sources': [{'url': 'https://unit.test/paper', 'kind': 'publication'}]}]}
        with tempfile.TemporaryDirectory() as directory:
            result = collect(manifest, directory, collector='测试', fetcher=fetch, summarize=True,
                             model=ModelClient(api_key='test', base_url='https://model.test/v1', sender=sender))
            person = result['people'][0]
            self.assertEqual(person['topics'], ['导航模型计算复用：通过跨帧 Token 缓存降低推理成本。'])
            self.assertEqual(person['evidence']['topics'][0]['snippets'], ['Alice proposes token caching for navigation models.'])
