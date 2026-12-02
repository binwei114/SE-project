import unittest

from tools.mentor_agent import gate


class GateTest(unittest.TestCase):
    def test_computer_page_passes_with_quote(self):
        text = '曹东刚\n职称：研究员\n研究方向：系统软件\n'
        result = gate.evaluate(text, 'https://cs.pku.edu.cn/x.htm')
        self.assertEqual(result['status'], 'pass')
        self.assertIn('系统软件', result['quote'])
        self.assertEqual(result['source_url'], 'https://cs.pku.edu.cn/x.htm')

    def test_unrelated_page_is_rejected(self):
        result = gate.evaluate('研究方向：宋代文学\n职称：教授\n', 'https://x.htm')
        self.assertEqual(result['status'], 'reject')

    def test_missing_page_is_unknown_not_rejected(self):
        result = gate.evaluate(None, None)
        self.assertEqual(result['status'], 'unknown')

    def test_english_terms_count(self):
        result = gate.evaluate('Research: Machine Learning and robotics', 'https://x.htm')
        self.assertEqual(result['status'], 'pass')


if __name__ == '__main__':
    unittest.main()
