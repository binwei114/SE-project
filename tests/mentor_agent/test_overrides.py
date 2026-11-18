import json
import os
import tempfile
import unittest

from tools.mentor_agent import overrides, result as result_mod


def person():
    data = result_mod.new_person({'sample_id': 'computer/曹东刚', 'name': '曹东刚',
                                  'college_id': 'computer', 'unit': '计算机学院',
                                  'entry_urls': ['https://cs.pku.edu.cn/a.htm']})
    data['email'] = {'value': 'wrong@pku.edu.cn', 'status': 'needs_review',
                     'evidence': [{'url': 'https://cs.pku.edu.cn/a.htm', 'snippet': 'x', 'method': 'rule'}]}
    data['status'] = 'done'
    return data


class OverrideTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.directory = os.path.join(self.tmp.name, 'manual_overrides')
        os.makedirs(self.directory)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, payload):
        path = overrides.path_for(self.directory, payload['sample_id'])
        with open(path, 'w', encoding='utf-8') as handle:
            json.dump(payload, handle, ensure_ascii=False)

    def test_override_replaces_machine_value_with_manual_evidence(self):
        self.write({'sample_id': 'computer/曹东刚', 'reviewer': '组员甲', 'reviewed_at': '2026-11-19',
                    'source_url': 'https://caodg.github.io/caodg/', 'note': '以本人主页为准',
                    'fields': {'email': 'caodg@pku.edu.cn'}})
        data = person()
        applied = overrides.attach(data, self.directory)
        self.assertEqual(applied, ['email'])
        self.assertEqual(data['email']['value'], 'caodg@pku.edu.cn')
        self.assertEqual(data['email']['evidence'][0]['method'], 'manual')
        self.assertEqual(data['status'], 'done')
        self.assertEqual(result_mod.validate(data), [])

    def test_override_without_source_is_rejected(self):
        self.write({'sample_id': 'computer/曹东刚', 'fields': {'email': 'x@pku.edu.cn'}})
        data = person()
        applied = overrides.attach(data, self.directory)
        self.assertEqual(applied, [])
        self.assertEqual(data['email']['value'], 'wrong@pku.edu.cn')
        self.assertIn('override_missing_source', [f['error_type'] for f in data['failures']])

    def test_null_field_clears_value(self):
        self.write({'sample_id': 'computer/曹东刚', 'source_url': 'https://cs.pku.edu.cn/a.htm',
                    'fields': {'email': None}})
        data = person()
        overrides.attach(data, self.directory)
        self.assertIsNone(data['email']['value'])
        self.assertEqual(data['email']['status'], 'not_provided')

    def test_changed_machine_result_marks_override_stale(self):
        state = {}
        self.write({'sample_id': 'computer/曹东刚', 'source_url': 'https://cs.pku.edu.cn/a.htm',
                    'fields': {'email': 'caodg@pku.edu.cn'}})
        overrides.attach(person(), self.directory, state)
        changed = person()
        changed['title'] = {'value': '教授', 'evidence': [{'url': 'x', 'snippet': 'y', 'method': 'rule'}]}
        overrides.attach(changed, self.directory, state)
        self.assertTrue(changed.get('override_stale'))


if __name__ == '__main__':
    unittest.main()
