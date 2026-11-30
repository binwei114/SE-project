import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from tests.mentor_agent.test_discover import FakeFetcher
from tests.mentor_agent.test_workstream_sources import HOME, HTML, OFFICIAL, entrance
from tools.mentor_agent import gate, result
from tools.mentor_agent.directions_map import STANDARD_DIRECTIONS, map_to_standard_directions
from tools.mentor_agent.gateway import Budget
from tools.mentor_agent.refine import llm_refine_person, refine_batch, verify_snippet
from tools.mentor_agent.sample import build_all


def record():
    sample = build_all({'entries': [entrance('computer', '张超 研究员', [OFFICIAL])]})['people'][0]
    return result.new_person(sample)


class DirectionTests(unittest.TestCase):
    def test_bilingual_mapping_covers_all_14_standard_directions(self):
        terms = ('计算生物学', 'quantum electronics', '阵列处理', 'CMOS', 'formal methods',
                 '自然语言处理', '无人机', 'distributed computing', '数据库',
                 'cryptography', '统计学习', '几何处理', 'human-computer interaction', 'FPGA')
        self.assertEqual(len(STANDARD_DIRECTIONS), len(terms))
        for term, expected in zip(terms, STANDARD_DIRECTIONS):
            with self.subTest(term=term):
                self.assertEqual(map_to_standard_directions([term], [])[0], expected)

    def test_specificity_and_input_sources(self):
        self.assertEqual(map_to_standard_directions(['具身智能'], [])[0], STANDARD_DIRECTIONS[6])
        self.assertEqual(map_to_standard_directions([], ['医学成像研究'], major='分子医学')[0],
                         STANDARD_DIRECTIONS[0])
        self.assertIn(STANDARD_DIRECTIONS[1], map_to_standard_directions([], [], description='开展光子与通信研究'))
        self.assertEqual(len(map_to_standard_directions(list(STANDARD_DIRECTIONS), [])), 4)
        self.assertEqual(map_to_standard_directions(['基础代数几何'], [], unit='计算机学院'), [])
        self.assertEqual(map_to_standard_directions(['plant painting gardens'], []), [])

    def test_gate_admits_interdisciplinary_research_and_excludes_unrelated_profiles(self):
        for direction in ('医学成像', '计算生物学', '光子', '量子电子', '统计学习'):
            self.assertEqual(gate.evaluate('研究方向：' + direction, OFFICIAL)['status'], 'pass')
        for direction in ('宋代文学', '基础代数几何'):
            self.assertEqual(gate.evaluate('研究方向：' + direction, OFFICIAL)['status'], 'reject')


class RefinementTests(unittest.TestCase):
    def test_llm_fills_only_evidenced_claims_and_preserves_existing_fields(self):
        raw = '张超现任研究员。所属部门为微电子学研究所。著名学者张超从事芯片设计。主持集成电路项目。研究方向为低功耗芯片。'
        page_text = raw + '团队在公开页面列出了进一步的研究课题和资料索引。'
        person = record()
        person['title'] = {'value': '长聘教授', 'evidence': [{'url': OFFICIAL}]}
        gateway = Mock()
        gateway.json_call.return_value = {
            'title': {'value': '研究员', 'snippet': '张超现任研究员。'},
            'major': {'value': '微电子学研究所', 'snippet': '所属部门为微电子学研究所。'},
            'raw_directions': [
                {'value': '低功耗芯片', 'snippet': '研究方向为 低功耗芯片。'},
                {'value': '机器学习', 'snippet': '研究方向为低功耗芯片。'},
            ],
            'topics': [{'value': '集成电路项目', 'snippet': '主持集成电路项目。'},
                       {'value': '量子计算', 'snippet': '并不存在的量子计算项目'}],
            'description_sentences': [
                {'text': '著名学者张超从事芯片设计。', 'snippet': '著名学者张超从事芯片设计。'},
                {'text': '研究方向为低功耗芯片。', 'snippet': '芯片'},
            ],
            'standard_directions': [
                {'value': '集成电路', 'snippet': '主持集成电路项目。'},
                {'value': '非标准标签', 'snippet': '主持集成电路项目。'},
                {'value': '人工智能', 'snippet': '张超从事人工智能。'},
            ],
        }
        self.assertTrue(llm_refine_person(person, page_text, OFFICIAL, gateway))
        self.assertEqual(gateway.json_call.call_args.kwargs, {'task': 'profile_refine', 'max_tokens': 900})
        self.assertIn(page_text, gateway.json_call.call_args.args[0])
        self.assertEqual(person['title']['value'], '长聘教授')
        self.assertEqual(person['major']['value'], '微电子学研究所')
        self.assertEqual(person['research_directions']['values'], ['低功耗芯片'])
        self.assertEqual(person['topics']['values'], ['集成电路项目'])
        self.assertEqual(person['standard_directions']['values'], ['集成电路'])
        self.assertEqual(person['description']['value'], '学者张超从事芯片设计。')
        self.assertEqual(person['description']['evidence'][0]['snippet'], '著名学者张超从事芯片设计。')
        self.assertEqual(result.validate(person), [])
        self.assertTrue(verify_snippet(' 张超现任\n研究员', page_text))
        self.assertFalse(verify_snippet('研究\t员', page_text))
        self.assertFalse(llm_refine_person(person, page_text, OFFICIAL, gateway))
        self.assertEqual(gateway.json_call.call_count, 1)

    def test_model_skips_short_and_missing_gateway_inputs(self):
        gateway = Mock()
        self.assertFalse(llm_refine_person(record(), '这里是简短说明', OFFICIAL, gateway))
        self.assertFalse(llm_refine_person(record(), '简介说明' * 25, OFFICIAL, None))
        gateway.json_call.assert_not_called()

    def test_no_fetch_repairs_legacy_url_roles_and_names_offline(self):
        old = record()
        old.update(sample_id='computer/张超 研究员', name='张超 研究员', entry_url=None, status='done')
        old['homepage'] = {'url': OFFICIAL, 'basis': 'search_verified',
                           'evidence': [{'url': OFFICIAL, 'snippet': '姓名核验'}]}
        old['homepage_candidates'] = [
            {'url': 'https://ignored.org', 'reason': 'name_not_prominent', 'basis': 'search_verified'},
            {'url': HOME, 'reason': None, 'basis': 'search_verified'},
        ]
        with tempfile.TemporaryDirectory() as directory:
            batch = Path(directory) / 'batch'
            output = Path(directory) / 'refined'
            result.save(old, batch / 'people' / 'computer__张超 研究员.json')
            fetcher = Mock(side_effect=AssertionError('network'))
            index = refine_batch(batch, output=output, fetch_missing=False, use_llm=True, fetcher=fetcher)
            refined = result.load(output / 'people' / 'computer__张超.json')
            self.assertTrue((batch / 'people' / 'computer__张超 研究员.json').exists())
            self.assertTrue((output / 'report.md').exists())
        fetcher.assert_not_called()
        self.assertEqual(index['sample_count'], 1)
        self.assertEqual(refined['entry_url'], OFFICIAL)
        self.assertEqual(refined['entry_basis'], 'search_official_entry')
        self.assertEqual(refined['homepage']['url'], HOME)
        self.assertEqual(refined['title']['value'], '研究员')
        self.assertEqual(refined['name'], '张超')

    def test_refetch_upgrades_dom_extraction_and_uses_only_opt_in_model(self):
        old = record()
        old.update(status='skipped', gate={'status': 'reject'})
        old['homepage'] = {'url': HOME, 'basis': 'official_linked', 'evidence': [{'url': OFFICIAL}]}
        old['title'] = {'value': '教授', 'evidence': [{'url': OFFICIAL, 'method': 'manual'}]}
        old['override'] = {'fields': ['title']}
        home_text = 'Home page with public research information and additional details about microelectronics research.'
        home = '<p>' + home_text + '</p>'
        fetcher = FakeFetcher({OFFICIAL: HTML, HOME: home})
        with tempfile.TemporaryDirectory() as directory:
            batch = Path(directory)
            result.save(old, batch / 'people' / 'computer__张超.json')
            refine_batch(batch, fetcher=fetcher, workers=1)
            stored = result.load(batch / 'people' / 'computer__张超.json')
            self.assertEqual(stored['major']['value'], '微电子学研究所')
            self.assertEqual(stored['title']['value'], '教授')
            self.assertEqual(stored['status'], 'done')
            self.assertEqual(stored['gate']['status'], 'pass')
            self.assertEqual(stored['research_directions']['values'], ['微电子', '集成电路'])
            self.assertEqual(len(stored['papers_from_homepage']), 1)
            gateway = Mock()
            gateway.budget = Budget(4)
            gateway.usage = []

            def respond(prompt, **kwargs):
                gateway.budget.charge('profile_refine')
                if home_text in prompt:
                    return {'description_sentences': [{'text': home_text, 'snippet': home_text}]}
                return {}

            gateway.json_call.side_effect = respond
            refine_batch(batch, fetcher=fetcher, workers=1, use_llm=True, make_gateway=lambda: gateway)
            stored = result.load(batch / 'people' / 'computer__张超.json')
        self.assertEqual(stored['description']['value'], home_text)
        self.assertEqual(stored['model_calls'], 2)
        self.assertEqual(fetcher.calls, [OFFICIAL, HOME, OFFICIAL, HOME])
