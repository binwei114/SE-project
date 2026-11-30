import json
import os
import tempfile
import unittest

from tools.mentor_agent import directory


def person(**overrides):
    data = {
        'sample_id': 'computer/x', 'name': '张伟', 'unit': '计算机学院', 'status': 'done',
        'unit_role': 'employer',
        'title': {'value': '教授', 'evidence': []},
        'research_directions': {'values': ['系统软件', '编译'], 'evidence': []},
        'homepage': {'url': 'https://x.org/a', 'basis': 'search_verified', 'evidence': []},
        'email': {'value': 'zw@pku.edu.cn', 'evidence': []},
        'papers_from_homepage': [{'title': 'A'}], 'papers_from_index': [],
        'failures': [], 'model_calls': 0,
    }
    data.update(overrides)
    return data


class DirectoryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.batch = os.path.join(self.tmp.name, 'batch')
        os.makedirs(os.path.join(self.batch, 'people'))
        with open(os.path.join(self.batch, 'index.json'), 'w', encoding='utf-8') as handle:
            json.dump({'generated_at': 'now', 'merge': {'natural_count': 1}}, handle)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, data):
        with open(os.path.join(self.batch, 'people', 'a.json'), 'w', encoding='utf-8') as handle:
            json.dump(data, handle, ensure_ascii=False)

    def test_renders_row_fields(self):
        self.write(person())
        body = open(directory.render(self.batch), encoding='utf-8').read()
        self.assertIn('张伟', body)
        self.assertIn('系统软件、编译', body)
        self.assertIn('mailto:zw@pku.edu.cn', body)
        self.assertIn('https://x.org/a', body)
        self.assertIn('搜索核实', body)

    def test_marks_admissions_host(self):
        self.write(person(unit_role='admissions_host', unit='软件与微电子学院'))
        body = open(directory.render(self.batch), encoding='utf-8').read()
        self.assertIn('招生</span>', body)

    def test_escapes_html(self):
        self.write(person(name='<img src=x onerror=alert(1)>'))
        body = open(directory.render(self.batch), encoding='utf-8').read()
        self.assertNotIn('<img src=x', body)
        self.assertIn('&lt;img', body)

    def test_filter_attributes_present(self):
        self.write(person())
        body = open(directory.render(self.batch), encoding='utf-8').read()
        self.assertIn('data-unit="计算机学院"', body)
        self.assertIn('data-hp="1"', body)
        self.assertIn('data-email="1"', body)


if __name__ == '__main__':
    unittest.main()
