import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.mentor_agent.test_discover import FakeFetcher
from tools.mentor_agent import discover, fields, pages, papers, result, sample
from tools.mentor_agent.run import run_batch


OFFICIAL = 'https://cs.pku.edu.cn/info/1004/1010.htm'
HOME = 'https://net.pku.edu.cn/~mentor/'
HTML = """
<title>张超</title><h1>张超</h1>
<p>所在部门：<br>微电子学研究所</p><p>职称：<br>研究员</p>
<h2>研究方向</h2><p>微电子、集成电路</p>
<p>个人主页：net.pku.edu.cn/~mentor/</p>
<h2>代表性学术论著</h2><ul>
<li>Zhang C. Circuit Optimization. Journal of Electronics, 2023.</li>
</ul>
"""


def entrance(college, name, urls=(), unit='计算机学院', category='在职教师'):
    return {'id': f'{college}-{name}', 'college_id': college, 'name': name, 'unit': unit,
            'profile_urls': list(urls), 'directories': [
                {'url': f'https://{college}.pku.edu.cn/sztd/', 'category_path': [category]},
            ]}


class SampleTests(unittest.TestCase):
    def test_legacy_entrances_and_cross_college_ambiguity(self):
        host = entrance('software', '张 超.', unit='软件与微电子学院', category='电子信息博士')
        employer = entrance('computer', '张超 研究员', [OFFICIAL])
        second = entrance('future', '张超', [OFFICIAL], unit='未来技术学院')
        manifest = sample.build_all({'entries': [host, employer, second]})
        admissions, profile, _ = manifest['people']
        self.assertEqual(profile['sample_id'], 'computer/张超')
        self.assertEqual(profile['raw_name'], '张超 研究员')
        self.assertEqual(profile['raw_sample_id'], 'computer/张超 研究员')
        self.assertEqual(profile['title_hint'], '研究员')
        self.assertEqual(admissions['cross_entry_urls'], [OFFICIAL])
        self.assertEqual(admissions['cross_employer_unit'], '计算机学院')
        second['profile_urls'] = ['https://future.pku.edu.cn/info/1/2.htm']
        self.assertNotIn('cross_entry_urls', sample.build_all({'entries': [host, employer, second]})['people'][0])
        with patch.object(sample, 'CURATED', [('computer', '张超')]):
            self.assertEqual(sample.build({'entries': [employer]})['people'][0], profile)

    def test_run_resumes_raw_filename_and_uses_cleaned_identity(self):
        snapshot = {'entries': [entrance('computer', '严 伟', [OFFICIAL])]}
        manifest = sample.build_all(snapshot)
        cached = result.new_person(manifest['people'][0])
        cached.update(name='严 伟', sample_id='computer/严 伟', status='done')
        with tempfile.TemporaryDirectory() as directory:
            result.save(cached, Path(directory) / 'people' / 'computer__严 伟.json')
            fetcher = FakeFetcher({})
            index = run_batch(manifest, directory, fetcher=fetcher, openalex=False)
            self.assertEqual(index['people'][0]['sample_id'], 'computer/严伟')
            self.assertEqual(fetcher.calls, [])

    def test_title_hint_requires_directory_evidence(self):
        manifest = sample.build_all({'entries': [entrance('computer', '张超 研究员')]})
        person = result.new_person(manifest['people'][0])
        fields.apply_title_hint(person)
        self.assertEqual(person['title']['value'], '研究员')
        self.assertEqual(person['title']['evidence'][0]['snippet'], '张超 研究员')
        person['title'] = {'value': None, 'evidence': []}
        person['directories'] = []
        fields.apply_title_hint(person)
        self.assertIsNone(person['title']['value'])


class SourceTests(unittest.TestCase):
    def test_url_classifier_handles_platforms_portals_and_lab_paths(self):
        for url in (HOME, 'https://icg.pku.edu.cn/zhang/', 'https://faculty.pku.edu.cn/u/',
                    'https://scholar.pku.edu.cn/u/', 'http://www.math.pku.edu.cn/teachers/aimy/',
                    'https://sites.google.com/site/example'):
            with self.subTest(url=url):
                self.assertEqual(pages.classify_url(url), 'personal_homepage')
        for url in (OFFICIAL, 'https://icg.pku.edu.cn/info/12/36.htm',
                    'https://vcl.pku.edu.cn/szll/example', 'https://www.ele.pku.edu.cn/somewhere',
                    'https://www.cs.pku.edu.cn.cn/normal'):
            with self.subTest(url=url):
                self.assertEqual(pages.classify_url(url), 'official_entry')

    def test_homepage_text_links_filter_cms_generic_and_scholar(self):
        text = ('个人主页：' + OFFICIAL + '\nHomepage: www.example.org/foo\n'
                'publications refer to\nhttp://www.math.pku.edu.cn/teachers/aimy/\n'
                'Homepage: https://scholar.google.com/citations?user=x\n主页：https://www.pku.edu.cn')
        links = discover.homepage_links({'text': text}, OFFICIAL)
        self.assertEqual([link['url'] for link in links],
                         ['https://www.example.org/foo', 'http://www.math.pku.edu.cn/teachers/aimy/'])

    def test_scheme_less_https_fetch_error_falls_back_to_http(self):
        http_home = 'http://net.pku.edu.cn/~mentor/'
        fetcher = FakeFetcher({OFFICIAL: HTML, http_home: '<p>Faculty research on integrated circuits.</p>'})
        found = discover.discover({'name': '张超', 'unit': '计算机学院'}, pages.read(fetcher, OFFICIAL),
                                  fetcher=fetcher, entry_url=OFFICIAL)
        self.assertEqual(found['homepage']['url'], http_home)
        self.assertEqual(fetcher.calls, [OFFICIAL, HOME, http_home])

    def test_cross_college_entry_is_verified_gated_and_extracted(self):
        host = entrance('software', '张 超', unit='软件与微电子学院', category='电子信息博士')
        employer = entrance('computer', '张超', [OFFICIAL])
        manifest = sample.build_all({'entries': [host, employer]})
        for research, status in [('集成电路', 'done'), ('宋代文学', 'skipped')]:
            with self.subTest(status=status), tempfile.TemporaryDirectory() as directory:
                html = HTML.replace('微电子、集成电路', research).replace('微电子学研究所', '研究中心')
                if status == 'skipped':
                    html = html.split('<p>个人主页')[0]
                fetcher = FakeFetcher({OFFICIAL: html, HOME: '<p>Faculty research on integrated circuits.</p>'})
                run_batch(manifest, directory, limit=1, fetcher=fetcher, openalex=False)
                person = result.load(Path(directory) / 'people' / 'software__张超.json')
                self.assertEqual(person['status'], status)
                self.assertEqual(person['entry_url'], OFFICIAL)
                self.assertEqual(person['entry_basis'], 'cross_college_entry')
                if status == 'done':
                    self.assertEqual(person['homepage']['url'], HOME)
                    self.assertEqual(person['title']['value'], '研究员')
                    self.assertEqual(person['major']['value'], '研究中心')
                    self.assertEqual(person['papers_from_homepage'][0]['source_url'], OFFICIAL)

    def test_verified_official_search_candidate_becomes_entry_only_if_missing(self):
        class Searcher:
            def search(self, query, *, limit):
                return [{'url': OFFICIAL}]

        page = HTML.split('<p>个人主页')[0]
        fetcher = FakeFetcher({OFFICIAL: page})
        for current in (None, 'https://ss.pku.edu.cn/info/2/3.htm'):
            found = discover.discover({'name': '张超', 'unit': '软件与微电子学院'}, None,
                                      fetcher=fetcher, entry_url=current, searcher=Searcher(), english=False)
            self.assertIsNone(found['homepage'])
            self.assertEqual(found['candidates'][0]['reason'], 'official_entry_page')
            if current:
                self.assertIsNone(found['discovered_entry'])
            else:
                self.assertEqual(found['discovered_entry']['url'], OFFICIAL)
                self.assertEqual(found['discovered_entry']['basis'], 'search_official_entry')


class EmailedAndPublishedTests(unittest.TestCase):
    def test_email_deobfuscation_preserves_verbatim_proof(self):
        for raw, expected in (
            ('lding[at]pku.edu.cn', 'lding@pku.edu.cn'),
            ('foo(at)pku(dot)edu[dot]cn', 'foo@pku.edu.cn'),
            ('myai at pku dot edu dot cn', 'myai@pku.edu.cn'),
            ('bar AT pku.edu.cn', 'bar@pku.edu.cn'),
            ('person{at}pku.edu.cn', 'person@pku.edu.cn'),
        ):
            with self.subTest(raw=raw):
                person = {}
                fields.apply(person, {}, {}, text='admin[at]pku.edu.cn\n电子邮件：' + raw,
                             url=OFFICIAL)
                self.assertEqual(person['email']['value'], expected)
                self.assertEqual(person['email']['evidence'][0]['snippet'], raw)
        self.assertEqual(fields.find_email('at pku dot edu dot cn, foo at nothing'), (None, None))

    def test_plain_text_bibliography_requires_year_and_citation_format(self):
        html = """
        <strong>代表作</strong>
        <p>发表SCI论文35篇，2023年统计。</p>
        <p>2023 experimental dataset details without citation formatting</p>
        <p>Author, A., Author, B., and Author, C. A Title. Journal, 2025. https://doi.org/10.1234/a.b.</p>
        <table><tr><td>Author. Another Paper. Proceedings, 2021.</td></tr></table>
        <p>研究兴趣</p><p>This should be ignored. Proceedings, 2024.</p>
        """
        page = pages.read(FakeFetcher({HOME: html}), HOME)
        result_list = papers.from_page(page)
        self.assertEqual([p['year'] for p in result_list], [2025, 2021])
        self.assertEqual(result_list[0]['url'], 'https://doi.org/10.1234/a.b')
        self.assertIsNone(result_list[1]['url'])
        self.assertEqual(result_list[1]['evidence']['snippet'], 'Author. Another Paper. Proceedings, 2021.')
