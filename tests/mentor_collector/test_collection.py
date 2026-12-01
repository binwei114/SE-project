import json
import tempfile
import unittest
from pathlib import Path

from tools.mentor_collector import collect


class CollectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.output = Path(self.tmp.name)
        self.pages = {
            'https://unit.test/list': '<a class="teacher" href="/alice">测试甲</a>',
            'https://unit.test/alice': '<main><h1>测试甲</h1><p>职称：教授</p><p>研究方向：人工智能</p><p>邮箱：alice@example.test</p></main>',
        }
        self.manifest = {'sources': [{
            'url': 'https://unit.test/list', 'type': 'directory',
            'unit': '测试学院', 'category_path': ['教研系列', '按名字'],
            'teacher_selector': 'a.teacher', 'refresh': 'profile',
        }]}

    def fetch(self, url, **kwargs):
        return {'url': url, 'body': self.pages[url].encode(), 'content_type': 'text/html; charset=utf-8'}

    def run_collection(self, **kwargs):
        return collect(self.manifest, self.output, collector='测试采集人', fetcher=self.fetch, **kwargs)

    def test_directory_to_evidenced_candidate_and_review_report(self):
        result = self.run_collection()
        self.assertEqual(len(result['people']), 1)
        person = result['people'][0]
        self.assertEqual(person['name'], '测试甲')
        self.assertEqual(person['affiliations'], ['测试学院'])
        self.assertEqual(person['email'], 'alice@example.test')
        self.assertEqual(person['directories'][0]['category_path'], ['教研系列', '按名字'])
        self.assertEqual(person['evidence']['name'][0]['url'], 'https://unit.test/alice')
        self.assertTrue((self.output / person['evidence']['name'][0]['artifact']).exists())
        self.assertEqual(result['batch']['review']['status'], 'pending')
        self.assertEqual(json.loads((self.output / 'candidates.json').read_text())['people'], result['people'])
        self.assertIn('测试甲', (self.output / 'report.md').read_text())

    def test_pagination_keeps_categories_and_same_names_remain_distinct(self):
        self.pages['https://unit.test/list'] += '<a class="next" href="/page2">下一页</a>'
        self.pages['https://unit.test/page2'] = '<a class="teacher" href="/alice#bio">测试甲</a><a class="teacher" href="/other">测试甲</a>'
        self.pages['https://unit.test/other'] = self.pages['https://unit.test/alice'].replace('alice@', 'other@')
        self.manifest['sources'][0]['pagination_selector'] = 'a.next'
        self.manifest['sources'].append(dict(self.manifest['sources'][0], category_path=['研究所', '测试所']))
        result = self.run_collection()
        self.assertEqual(len(result['people']), 2)
        self.assertEqual(len(result['people'][0]['directories']), 2)
        self.assertEqual(len({p['id'] for p in result['people']}), 2)
        again = self.run_collection()
        self.assertEqual([p['id'] for p in result['people']], [p['id'] for p in again['people']])

    def test_admissions_require_explicit_levels_and_preserve_time_evidence(self):
        cases = [
            ('长期招收硕士和博士研究生，欢迎联系。', ['masters', 'doctoral'], 'long_term', None),
            ('发布时间：2026年。招收2027年博士研究生。', ['doctoral'], 'year_specific', 2027),
            ('2024年硕士招生，报名已截止。', ['masters'], 'historical', 2024),
            ('2024年招收硕士研究生。', ['masters'], 'year_specific', 2024),
            ('教授，博士生导师，欢迎联系。', [], 'not_found', None),
            ('欢迎申请加入课题组。', [], 'not_found', None),
        ]
        for text, levels, status, year in cases:
            with self.subTest(text=text):
                self.pages['https://unit.test/alice'] = '<h1>测试甲</h1><p>研究方向：人工智能</p><p>' + text + '</p>'
                person = self.run_collection()['people'][0]
                self.assertEqual(person['admission_status'], status)
                if levels:
                    admission = person['admissions'][0]
                    self.assertEqual(admission['levels'], levels)
                    self.assertEqual(admission['year'], year)
                    self.assertEqual(admission['url'], 'https://unit.test/alice')
                    self.assertIn(text.split('。')[-2], admission['quote'])
                    self.assertFalse(admission['current_quota_verified'])
                else:
                    self.assertEqual(person['admissions'], [])

    def test_refresh_reports_changes_and_failure_preserves_last_success(self):
        first = self.run_collection()
        old_path = self.output / 'previous.json'
        old_path.write_text(json.dumps(first))
        unchanged = self.run_collection(previous=old_path)
        self.assertEqual(unchanged['changes'], [])
        self.pages['https://unit.test/alice'] += '<p>研究方向：机器学习</p>'
        changed = self.run_collection(previous=old_path)
        self.assertTrue(any(c['kind'] == 'modified' for c in changed['changes']))
        del self.pages['https://unit.test/alice']
        failed = self.run_collection(previous=old_path)
        self.assertEqual(failed['people'][0]['email'], first['people'][0]['email'])
        self.assertEqual(failed['people'][0]['admission_status'], first['people'][0]['admission_status'])
        self.assertTrue(failed['failures'])
        self.assertFalse(any(c['kind'] == 'removed' for c in failed['changes']))

    def test_fields_and_direct_publications_keep_sources_without_filling_missing_values(self):
        self.pages['https://unit.test/alice'] += ('<p>专业：计算机科学</p><p>简介：从事智能系统研究</p>'
            '<p>课题：安全学习</p><a href="/pub">Publications</a><a href="/admission">招生说明</a>')
        self.pages['https://unit.test/pub'] = '<main><h1>Selected publications</h1><ul><li>2025 <a href="/paper.pdf">Test Paper</a></li><li><a href="/paper2">Undated Paper</a></li></ul><a href="/unbounded">More</a></main>'
        self.pages['https://unit.test/admission'] = '<p>长期招收博士研究生，招生依托单位：测试交叉学院。</p>'
        person = self.run_collection()['people'][0]
        self.assertEqual(person['title'], '教授')
        self.assertEqual(person['major'], '计算机科学')
        self.assertIn('人工智能', person['research_directions'])
        self.assertEqual(person['topics'], ['安全学习'])
        self.assertEqual(person['papers'][0]['title'], 'Test Paper')
        self.assertEqual(person['papers'][0]['year'], 2025)
        self.assertIsNone(person['papers'][1]['year'])
        self.assertEqual(person['papers'][0]['source_url'], 'https://unit.test/pub')
        self.assertEqual(person['paper_scope'], 'homepage_and_direct_publications_only')
        self.assertEqual(person['admissions'][0]['hosting_unit'], '测试交叉学院')
        self.assertEqual(person['admissions'][0]['url'], 'https://unit.test/admission')
        self.assertEqual(person['affiliations'], ['测试学院'])
        self.assertEqual(person['relevance']['status'], 'supported')
        self.assertIn('title', person['evidence'])

    def test_mixed_image_email_preserves_image_and_uncertain_results(self):
        from tools.mentor_collector.model import ModelClient
        import base64
        # Synthetic 1x1 PNG; mocked OCR is not a real accuracy measurement.
        png = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=')
        self.pages['https://unit.test/alice'] = '<h1>测试甲</h1><p>研究方向：人工智能</p><p>邮箱：alice<img src="/at.png">example.test</p>'
        fetch = self.fetch
        def image_fetch(url, **kwargs):
            return {'url': url, 'body': png, 'content_type': 'image/png'} if url.endswith('.png') else fetch(url)
        requests = []
        def send(url, payload, headers):
            requests.append(payload)
            return {'choices': [{'message': {'content': json.dumps({'text': '@', 'uncertain': False})}}],
                    'usage': {'total_tokens': 12}}
        client = ModelClient(api_key='synthetic-secret', base_url='https://model.test/v1', sender=send)
        result = collect(self.manifest, self.output, collector='测试', fetcher=image_fetch, model=client)
        person = result['people'][0]
        self.assertEqual(person['email'], 'alice@example.test')
        self.assertEqual(person['email_status'], 'needs_review')
        self.assertTrue(person['evidence']['email'][0]['image_artifacts'])
        self.assertEqual(result['model_usage'][0]['usage']['total_tokens'], 12)
        self.assertTrue(requests[0]['messages'][0]['content'][1]['image_url']['url'].startswith('data:image/png;base64,'))
        self.assertNotIn('synthetic-secret', (self.output / 'candidates.json').read_text())
        def uncertain_send(url, payload, headers):
            return {'choices': [{'message': {'content': '{"text":"?", "uncertain":true}'}}]}
        uncertain = ModelClient(api_key='x', base_url='https://model.test/v1', sender=uncertain_send)
        result = collect(self.manifest, self.output, collector='测试', fetcher=image_fetch, model=uncertain)
        self.assertIsNone(result['people'][0]['email'])
        self.assertEqual(result['people'][0]['email_status'], 'needs_review')

    def test_explicit_shared_homepage_merges_units_and_keeps_conflicting_fields(self):
        shared = '<a href="https://lab.test/alice">个人主页</a>'
        self.pages['https://unit.test/alice'] += shared
        self.pages['https://unit.test/list2'] = '<a class="teacher" href="/alias">测试甲</a>'
        self.pages['https://unit.test/alias'] = self.pages['https://unit.test/alice'].replace('教授', '副教授')
        self.pages['https://lab.test/alice'] = '<h1>测试甲</h1><p>研究方向：机器学习</p>'
        self.manifest['sources'].append(dict(self.manifest['sources'][0], url='https://unit.test/list2', unit='测试交叉学院'))
        result = self.run_collection()
        self.assertEqual(len(result['people']), 1)
        person = result['people'][0]
        self.assertEqual(set(person['affiliations']), {'测试学院', '测试交叉学院'})
        self.assertEqual(len(person['directories']), 2)
        self.assertTrue(person['conflicts'])
        self.assertIn('https://lab.test/alice', person['identity_urls'])
        old_path = self.output / 'previous.json'
        old_path.write_text(json.dumps(result))
        self.manifest['sources'].reverse()
        again = self.run_collection(previous=old_path)
        self.assertEqual(again['people'][0]['id'], person['id'])

    def test_admissions_only_refresh_keeps_profile_and_failed_admission_evidence(self):
        self.pages['https://unit.test/alice'] += '<a href="/admission">招生说明</a>'
        self.pages['https://unit.test/admission'] = '<p>长期招收博士研究生。</p>'
        first = self.run_collection()
        previous = self.output / 'previous.json'
        previous.write_text(json.dumps(first))
        self.pages['https://unit.test/alice'] = self.pages['https://unit.test/alice'].replace('alice@', 'changed@')
        self.pages['https://unit.test/admission'] = '<p>招收2027年硕士研究生。</p>'
        result = self.run_collection(previous=previous, refresh='admissions')
        self.assertEqual(result['people'][0]['email'], 'alice@example.test')
        self.assertEqual(result['people'][0]['admissions'][0]['levels'], ['masters'])
        del self.pages['https://unit.test/admission']
        failed = self.run_collection(previous=previous, refresh='admissions')
        self.assertEqual(failed['people'][0]['admissions'], first['people'][0]['admissions'])

    def test_profile_source_uses_configured_name_and_content_selectors(self):
        self.manifest = {'sources': [{'url': 'https://unit.test/alice', 'type': 'profile',
            'unit': '测试学院', 'category_path': ['教研系列'], 'refresh': 'profile',
            'name_selector': '.bio h3', 'content_selector': '.bio'}]}
        self.pages['https://unit.test/alice'] = '<h1>师资队伍</h1><nav><a href="/wrong">全院招生</a></nav><section class="bio"><h3>测试甲</h3><p>职称：教授</p><p>研究方向：人工智能</p></section>'
        person = self.run_collection()['people'][0]
        self.assertEqual(person['name'], '测试甲')
        self.assertEqual(person['title'], '教授')
        self.assertFalse(person['admissions'])

    def test_empty_directory_is_reported_and_previous_people_are_not_deleted(self):
        first = self.run_collection()
        previous = self.output / 'previous.json'
        previous.write_text(json.dumps(first))
        self.pages['https://unit.test/list'] = '<h1>改版后目录</h1>'
        result = self.run_collection(previous=previous)
        self.assertEqual(result['people'], first['people'])
        self.assertTrue(any(f['status'] == 'teacher_selector_empty' for f in result['failures']))

    def test_same_profile_in_two_units_keeps_both_affiliation_evidences(self):
        self.manifest['sources'].append(dict(self.manifest['sources'][0], unit='测试交叉学院'))
        person = self.run_collection()['people'][0]
        self.assertEqual(set(person['affiliations']), {'测试学院', '测试交叉学院'})
        self.assertEqual(len(person['evidence']['affiliations']), 2)

    def test_papers_on_linked_homepage_and_its_publications_page_are_in_scope(self):
        self.pages['https://unit.test/alice'] += '<a href="https://lab.test/alice">个人主页</a>'
        self.pages['https://lab.test/alice'] = '<main><p>专业：计算机科学</p><a href="/publications">Publications</a><ul class="papers"><li><a href="/paper">Home Paper</a> 2025</li></ul></main>'
        self.pages['https://lab.test/publications'] = '<li><a href="/paper2">Linked Paper</a> 2026</li>'
        self.manifest['sources'][0]['paper_selector'] = 'li'
        person = self.run_collection()['people'][0]
        self.assertEqual({p['title'] for p in person['papers']}, {'Home Paper', 'Linked Paper'})
        self.assertEqual(person['major'], '计算机科学')

    def test_successful_complete_directory_can_flag_possible_removal_without_deleting(self):
        self.pages['https://unit.test/list'] += '<a class="teacher" href="/other">测试乙</a>'
        self.pages['https://unit.test/other'] = '<h1>测试乙</h1><p>研究方向：计算机网络</p>'
        first = self.run_collection()
        previous = self.output / 'previous.json'
        previous.write_text(json.dumps(first))
        self.pages['https://unit.test/list'] = '<a class="teacher" href="/other">测试乙</a>'
        result = self.run_collection(previous=previous)
        self.assertEqual(len(result['people']), 2)
        self.assertTrue(any(c['kind'] == 'possibly_removed' and c['person_id'] == first['people'][0]['id'] for c in result['changes']))

    def test_report_lists_field_evidence_missing_values_and_sample_coverage(self):
        self.run_collection()
        report = (self.output / 'report.md').read_text()
        self.assertIn('alice@example.test', report)
        self.assertIn('evidence/', report)
        self.assertIn('测试学院', report)
        self.assertIn('未提供', report)
        self.assertIn('实际样本覆盖', report)

    def test_failed_external_homepage_keeps_previous_fields_and_papers(self):
        self.pages['https://unit.test/alice'] = '<h1>测试甲</h1><p>研究方向：人工智能</p><a href="https://lab.test/alice">个人主页</a>'
        self.pages['https://lab.test/alice'] = '<p>邮箱：alice@example.test</p><ul class="papers"><li><a href="/paper">Test Paper</a> 2025</li></ul>'
        first = self.run_collection()
        previous = self.output / 'previous.json'
        previous.write_text(json.dumps(first))
        del self.pages['https://lab.test/alice']
        result = self.run_collection(previous=previous)
        self.assertEqual(result['people'][0]['email'], 'alice@example.test')
        self.assertEqual(result['people'][0]['papers'], first['people'][0]['papers'])

    def test_explicit_past_deadline_marks_history_without_using_publication_year(self):
        self.pages['https://unit.test/alice'] += '<p>招收2027年博士研究生，截止日期：2020年10月01日。</p>'
        item = self.run_collection()['people'][0]['admissions'][0]
        self.assertEqual(item['status'], 'historical')
        self.assertEqual(item['year'], 2027)
        self.assertEqual(item['deadline'], '2020年10月01日')

    def test_reference_glyph_restores_mixed_email_only_for_exact_image_hash(self):
        import hashlib
        from tools.mentor_collector.model import ModelClient
        image_bytes = b'synthetic-reference-glyph'
        self.pages['https://unit.test/alice'] = '<h1>测试甲</h1><p>邮箱：alice<img src="/glyph.png">example.test</p>'
        source = self.manifest['sources'][0]
        source['image_transcriptions'] = {hashlib.sha256(image_bytes).hexdigest(): {
            'text': '@', 'reference_url': 'https://unit.test/glyph.png', 'basis': 'provided_reference'}}
        fetch = self.fetch
        current_image = [image_bytes]
        def image_fetch(url, **kwargs):
            return {'url': url, 'body': current_image[0], 'content_type': 'image/png'} if url.endswith('.png') else fetch(url)
        def send(url, payload, headers):
            return {'choices': [{'message': {'content': '{"text":"?", "uncertain":true}'}}]}
        model = ModelClient(api_key='test', base_url='https://model.test/v1', sender=send)
        result = collect(self.manifest, self.output, collector='测试', fetcher=image_fetch, model=model)
        person = result['people'][0]
        self.assertEqual(person['email'], 'alice@example.test')
        self.assertEqual(person['email_status'], 'needs_review')
        self.assertEqual(person['evidence']['email'][0]['recognition'][0]['method'], 'reference_glyph')
        self.assertEqual(result['model_usage'], [])
        current_image[0] = b'different-glyph'
        changed = collect(self.manifest, self.output, collector='测试', fetcher=image_fetch, model=model)
        self.assertIsNone(changed['people'][0]['email'])

    def test_institute_is_extracted_separately_from_major_with_source_evidence(self):
        self.pages['https://unit.test/alice'] += '<p><b>研究所：</b>测试系统研究所</p>'
        person = self.run_collection()['people'][0]
        self.assertEqual(person['institute'], '测试系统研究所')
        self.assertIsNone(person['major'])
        self.assertEqual(person['evidence']['institute'][0]['snippet'], '测试系统研究所')
        self.assertEqual(person['evidence']['institute'][0]['url'], 'https://unit.test/alice')


if __name__ == '__main__':
    unittest.main()
