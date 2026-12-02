import unittest

from tools.mentor_agent import search


class SearchTest(unittest.TestCase):
    def test_extracts_and_dedupes_urls(self):
        text = '主页：https://net.pku.edu.cn/~bkg/\n重复 https://net.pku.edu.cn/~bkg/ 。'
        self.assertEqual(search.extract_urls(text, limit=3), ['https://net.pku.edu.cn/~bkg/'])

    def test_strips_trailing_punctuation_and_fragment(self):
        urls = search.extract_urls('见 https://example.org/a.htm#top。', limit=3)
        self.assertEqual(urls, ['https://example.org/a.htm'])

    def test_rejects_credentials_in_url(self):
        self.assertEqual(search.extract_urls('https://user:pw@example.org/a', limit=3), [])

    def test_limit_is_respected(self):
        text = ' '.join('https://example.org/%d' % i for i in range(6))
        self.assertEqual(len(search.extract_urls(text, limit=2)), 2)

    def test_queries_include_name_and_unit(self):
        query = search.homepage_query('边凯归', '计算机学院')
        self.assertIn('边凯归', query)
        self.assertIn('计算机学院', query)

    def test_scholar_detection(self):
        self.assertTrue(search.is_scholar('https://scholar.google.com/citations?user=x'))
        self.assertFalse(search.is_scholar('https://scholar.google.com.evil.org/x'))


if __name__ == '__main__':
    unittest.main()
