import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.mentor_agent.test_discover import FakeFetcher
from tests.mentor_agent.test_workstream_sources import HOME, HTML, OFFICIAL, entrance
from tools.mentor_agent import cli, merge, result
from tools.mentor_agent.export_batch import export_batch
from tools.mentor_agent.sample import build_all


def _value(value, url=OFFICIAL):
    return {'value': value, 'evidence': [result.evidence(url, value, 'rule')]}


def _values(*values):
    return {'values': list(values), 'evidence': [result.evidence(OFFICIAL, v, 'rule') for v in values]}


def _person(college, name, unit, url=None, category='在职教师'):
    sample = build_all({'entries': [entrance(college, name, [url] if url else [], unit, category)]})['people'][0]
    person = result.new_person(sample)
    person.update(status='done', gate={'status': 'pass'}, title=_value('副教授'),
                  research_directions=_values('机器学习'))
    return person


class ExportTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.out = self.root / 'manifest.json'

    def save(self, person, filename=None):
        result.save(person, self.root / 'people' / (result.slug(filename or person['sample_id']) + '.json'))

    def test_normalized_entry_homepage_and_email_are_strong_merge_links(self):
        a = _person('computer', '张超', '计算机学院', OFFICIAL + '#anchor')
        b = _person('software', '张超', '软件与微电子学院', OFFICIAL.replace('https://cs', 'http://CS'))
        b['email'] = _value('ZHANG@pku.edu.cn')
        c = _person('future', '张超', '未来技术学院')
        c['email'] = _value('zhang@PKU.EDU.CN')
        d = _person('math', '张超', '数学科学学院')
        self.assertEqual(merge.merge([a, b, c, d])['natural_count'], 2)
        c['email'] = {}
        c['homepage'] = {'url': OFFICIAL + '/#bio'}
        self.assertEqual(merge.merge([a, b, c, d])['natural_count'], 2)

    def test_export_merges_evidenced_fields_repairs_legacy_and_enforces_limits(self):
        a = _person('computer', '张 超.', '计算机学院', OFFICIAL)
        a.update(title=_value('研究员'), major=_value('微电子学研究所'),
                 email=_value('mentor@pku.edu.cn'), office=_value('理科楼 123'),
                 description=_value('张超是著名学者。主持微电子研究。\n荣获某奖。'))
        a['research_directions'] = _values('无线网络、移动计算、社交网络、网络安全',
                                          '研究包括多项技术，团队持续开展实验，研究结果应用于多个系统。')
        a['papers_from_index'] = [{'title': 'Paper one', 'url': 'https://index.org/one'},
                                  {'title': 'Index fallback', 'url': 'https://invalid host/a'}]
        a['papers_from_homepage'] = [{'title': 'Paper one', 'url': None, 'source_url': HOME},
                                     {'title': 'Paper two', 'url': 'javascript:paper', 'source_url': HOME}]
        a['homepage'] = {'url': OFFICIAL, 'basis': 'search_verified', 'evidence': [{'url': OFFICIAL}]}
        a['homepage_candidates'] = [{'url': HOME, 'verified': True, 'basis': 'search_verified'}]
        b = _person('software', '张超', '软件与微电子学院', OFFICIAL, '博士生导师')
        b.update(phone=_value('010-12345678'), major=_value('某学院'), topics=_values('课题甲', '课题甲', '长' * 250))
        b['standard_directions'] = _values('集成电路', '未收录')
        self.save(a, 'computer/张 超.')
        self.save(b)
        entrance_path = self.root / 'entrances.json'
        result.save({'scope': '测试范围', 'entries': [entrance('computer', '张 超.', [OFFICIAL])]},
                    entrance_path)
        manifest = export_batch(self.root, 'batch-1', self.out, entrance_path)
        self.assertEqual(json.loads(self.out.read_text()), manifest)
        self.assertEqual(manifest['scope'], '测试范围')
        self.assertEqual(manifest['schema_version'], 1)
        self.assertEqual(manifest['batch_id'], 'batch-1')
        self.assertTrue(manifest['generated_at'].endswith('+00:00'))
        self.assertEqual(manifest['summary']['source_records'], 2)
        self.assertEqual(manifest['summary']['natural_people'], 1)
        self.assertEqual(manifest['summary']['ready_count'], 1)
        row, = manifest['items']
        self.assertEqual(row['sample_ids'], ['computer/张超', 'software/张超'])
        self.assertEqual(row['name'], '张超')
        self.assertEqual(row['title'], '研究员')
        self.assertEqual(row['major'], '微电子学研究所')
        self.assertEqual(row['college'], '计算机学院（兼软件与微电子学院招生依托）')
        self.assertEqual(row['source_url'], OFFICIAL)
        self.assertEqual(row['homepage_url'], HOME)
        self.assertEqual(row['papers'], [{'title': 'Paper one', 'url': HOME}, {'title': 'Paper two', 'url': HOME},
                                        {'title': 'Index fallback', 'url': OFFICIAL}])
        self.assertEqual(row['tags'][:4], ['无线网络', '移动计算', '社交网络', '网络安全'])
        self.assertIn('软件与微电子学院招生依托', row['tags'])
        self.assertEqual(row['topics'], ['课题甲', '长' * 199 + '…'])
        self.assertIn('集成电路', row['research_directions'])
        self.assertNotIn('未收录', row['research_directions'])
        self.assertNotIn('著名', row['description'])
        self.assertNotIn('荣获', row['description'])
        self.assertIn('【公开信息】电子邮箱：mentor@pku.edu.cn；办公地点：理科楼 123', row['description'])
        self.assertIn('办公电话：010-12345678；来源核验：北大官方条目', row['description'])
        self.assertEqual(len(row['provenance']), 2)

    def test_exclusions_and_verified_pku_homepage_source_fallback(self):
        rejected = _person('computer', '张甲', '计算机学院', OFFICIAL)
        rejected['gate']['status'] = 'reject'
        skipped = _person('soil', '张甲', '测试学院', OFFICIAL)
        skipped['status'] = 'skipped'
        need_title = _person('computer', '张乙', '计算机学院', OFFICIAL)
        need_title['title']['evidence'] = []
        need_source = _person('computer', '张丙', '计算机学院')
        need_source['homepage'] = {'url': 'https://example.org/page', 'basis': 'search_verified',
                                   'evidence': [result.evidence(OFFICIAL, '来源', 'search')]}
        unmapped = _person('computer', '张丁', '计算机学院', OFFICIAL)
        unmapped['research_directions'] = _values('基础代数几何')
        host_only = _person('software', '张戊', '软件与微电子学院', category='硕士导师')
        host_only['homepage'] = {'url': HOME, 'basis': 'official_linked',
                                 'evidence': [result.evidence(OFFICIAL, '公开个人主页', 'rule')]}
        no_evidence = _person('test', '张戌', '测试学院')
        no_evidence['homepage'] = {'url': HOME, 'basis': 'search_verified', 'evidence': []}
        for person in (rejected, skipped, need_title, need_source, unmapped, host_only, no_evidence):
            self.save(person)
        manifest = export_batch(self.root, 'test', self.out)
        self.assertEqual(manifest['summary']['excluded_reasons'],
                         {'gate_rejected': 1, 'missing_title': 1, 'missing_source_url': 2, 'unmapped_direction': 1})
        row, = manifest['items']
        self.assertEqual(row['college'], '软件与微电子学院（招生依托）')
        self.assertEqual(row['source_url'], HOME)

    def test_aais_evidenced_employment_and_manifest_limits(self):
        aais = _person('interdisciplinary', '张' * 120, '前沿交叉学科研究院', OFFICIAL)
        aais.update(employer_unit=_value('心理与认知科学学院'), major=_value('学' * 120),
                    title=_value('Senior Principal Research Scientist ' * 3), description=_value('从事研究。' * 600),
                    topics=_values(*(f'项目{n}' for n in range(15))))
        aais['papers_from_homepage'] = [{'title': f'[1] Paper {n}: ' + 'a' * 520} for n in range(15)]
        self.save(aais)
        row, = export_batch(self.root, 'test', self.out)['items']
        self.assertEqual(row['college'], '前沿交叉学科研究院（兼心理与认知科学学院）')
        self.assertEqual((len(row['name']), len(row['major'])), (100, 100))
        self.assertLessEqual(len(row['title']), 50)
        self.assertLessEqual(len(row['description']), 2000)
        self.assertIn('来源核验', row['description'])
        self.assertEqual(len(row['topics']), 10)
        self.assertEqual(len(row['papers']), 10)
        self.assertEqual(len(row['papers'][0]['title']), 500)
        self.assertFalse(row['papers'][0]['title'].startswith('[1]'))
        self.assertTrue(all(p['url'] == OFFICIAL for p in row['papers']))

    def test_long_unicode_slug_fits_filesystem_name_limit(self):
        sample_id = 'interdisciplinary/' + '张' * 120
        slug = result.slug(sample_id)
        self.assertLessEqual(len((slug + '.json').encode('utf-8')), 255)
        self.assertTrue(slug.startswith('interdisciplinary__'))
        self.assertEqual(slug, result.slug(sample_id))
        other = result.slug('interdisciplinary/' + '张' * 119 + '李')
        self.assertNotEqual(slug, other)

    def test_cli_pipeline_export_and_refine(self):
        entrances = self.root / 'entrances.json'
        result.save({'entries': [entrance('computer', '张超 研究员', [OFFICIAL])]}, entrances)
        batch = self.root / 'pipeline'
        fetcher = FakeFetcher({OFFICIAL: HTML, HOME: '<p>Research group in microelectronics and circuit design.</p>'})
        with patch.object(cli, 'Fetcher', return_value=fetcher):
            status = cli.main(['pipeline', '--entrances', str(entrances), '--output', str(batch),
                               '--batch-id', 'test-pipeline', '--workers', '1', '--no-model',
                               '--no-openalex', '--search', 'none', '--env-file', str(self.root / 'absent')])
        self.assertEqual(status, 0)
        self.assertTrue((batch / 'samples.json').exists())
        self.assertEqual(result.load(batch / 'manifest.json')['summary']['ready_count'], 1)
        refined = self.root / 'refined'
        self.assertEqual(cli.main(['refine', '--batch', str(batch), '--output', str(refined),
                                   '--no-fetch', '--workers', '2', '--entrances', str(entrances)]), 0)
        self.assertEqual(cli.main(['export', '--batch', str(refined), '--batch-id', 'test-refine',
                                   '--output', str(self.out), '--entrances', str(entrances)]), 0)
        self.assertEqual(result.load(self.out)['summary']['ready_count'], 1)

    def test_distinct_legacy_records_with_colliding_clean_ids_survive_resume_and_refine(self):
        from tools.mentor_agent.refine import refine_batch
        from tools.mentor_agent.run import run_batch

        distinct = 'https://ic.pku.edu.cn/szdw/renyuan/ww2/index.htm'
        entries = [entrance('circuits', '王玮', [OFFICIAL]), entrance('circuits', '王玮.', [distinct])]
        for entry, title in zip(entries, ('长聘教授', '高级工程师')):
            person = _person('circuits', entry['name'], '集成电路学院', entry['profile_urls'][0])
            person.update(name=entry['name'], sample_id='circuits/' + entry['name'],
                          title=_value(title, entry['profile_urls'][0]))
            self.save(person)
        entrances = self.root / 'entrances.json'
        result.save({'entries': entries}, entrances)
        fetcher = FakeFetcher({})
        index = run_batch(build_all({'entries': entries}), self.root, fetcher=fetcher, openalex=False)
        self.assertEqual(index['sample_count'], 2)
        self.assertEqual(fetcher.calls, [])
        refine_batch(self.root, entrances, fetch_missing=False)
        manifest = export_batch(self.root, 'test-collision', self.out, entrances)
        items = manifest['items']
        self.assertEqual(manifest['summary']['source_records'], 2)
        self.assertEqual({item['name'] for item in items}, {'王玮'})
        self.assertEqual({item['source_url'] for item in items}, {OFFICIAL, distinct})
        self.assertEqual({item['person_key'] for item in items}, {'circuits/王玮', 'circuits/王玮.'})
