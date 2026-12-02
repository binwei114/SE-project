import json
import os
import tempfile
import unittest

from tools.mentor_agent import preview


def person(**overrides):
    data = {
        'sample_id': 'computer/x', 'name': '张三', 'unit': '计算机学院', 'status': 'done',
        'title': {'value': '教授', 'evidence': [{'url': 'https://cs.pku.edu.cn/a.htm',
                                                'snippet': '职称：教授', 'method': 'rule'}]},
        'research_directions': {'values': ['系统软件'], 'evidence': []},
        'description': {'value': None, 'evidence': []},
        'homepage': {'url': 'https://x.org/a', 'basis': 'search_verified', 'tier': 'T3',
                     'evidence': [{'url': 'https://x.org/a', 'snippet': '命中 name', 'method': 'search'}]},
        'email': {'value': 'x@pku.edu.cn', 'status': 'needs_review', 'evidence': []},
        'phone': {'value': None, 'evidence': []}, 'office': {'value': None, 'evidence': []},
        'papers_from_homepage': [{'title': 'A Paper', 'year': 2020, 'url': 'https://x.org/p'}],
        'papers_from_index': [], 'failures': [], 'model_calls': 1,
    }
    data.update(overrides)
    return data


class PreviewTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.batch = os.path.join(self.tmp.name, 'batch')
        os.makedirs(os.path.join(self.batch, 'people'))
        with open(os.path.join(self.batch, 'index.json'), 'w', encoding='utf-8') as handle:
            json.dump({'generated_at': 'now', 'scope': 'test', 'model_calls': 1,
                       'merge': {'natural_count': 1}}, handle)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, data, name='a.json'):
        with open(os.path.join(self.batch, 'people', name), 'w', encoding='utf-8') as handle:
            json.dump(data, handle, ensure_ascii=False)

    def test_renders_fields_and_counts(self):
        self.write(person())
        target = preview.render(self.batch)
        body = open(target, encoding='utf-8').read()
        self.assertIn('张三', body)
        self.assertIn('系统软件', body)
        self.assertIn('https://x.org/a', body)
        self.assertIn('搜索核实', body)

    def test_escapes_html_in_values(self):
        self.write(person(name='<script>alert(1)</script>'))
        body = open(preview.render(self.batch), encoding='utf-8').read()
        self.assertNotIn('<script>alert(1)</script>', body)
        self.assertIn('&lt;script&gt;', body)

    def test_empty_batch_still_renders(self):
        body = open(preview.render(self.batch), encoding='utf-8').read()
        self.assertIn('人物（0）', body)


if __name__ == '__main__':
    unittest.main()
