import unittest

from bs4 import BeautifulSoup

from tools.mentor_collector.extract import page_text, profile_fields
from tools.mentor_collector.names import clean_person_name


class ProfileFieldsTests(unittest.TestCase):
    def test_name_variants(self):
        for raw, expected in (
            ('  王玮. ', ('王玮', None)),
            ('严 伟', ('严伟', None)),
            ('蒋   杰', ('蒋杰', None)),
            ('张超 研究员', ('张超', '研究员')),
            ('段小洁 特聘研究员', ('段小洁', '特聘研究员')),
            ('郑 乙 长聘副教授', ('郑乙', '长聘副教授')),
            ('Carlos  Ibáñez', ('Carlos Ibáñez', None)),
            ('Jackson Champer', ('Jackson Champer', None)),
        ):
            with self.subTest(raw=raw):
                self.assertEqual(clean_person_name(raw), expected)

    def test_multiline_table_and_standalone_sections(self):
        html = """
        <nav>职称：教授</nav><div class="aside-menu">研究方向：宋代文学</div>
        <div class="letterList">教师列表</div><div class="sub_left">通信</div>
        <div class="leftList">密码学</div><h1>测试甲</h1>
        <div>职称：<br>研究员</div>
        <table><tr><th>所在部门</th><td>统计学教研室</td></tr>
        <tr><td>所在院系：</td><td>心理与认知科学学院</td></tr></table>
        <div>现任：<br>软件工程与数据技术系副系主任</div>
        <p><strong>个人简历</strong></p>
        <p>2012年获博士学位，现从事统计学习研究。</p>
        <p>获奖记录</p><p>某教学奖</p>
        <div>主要研究方向</div><ul><li>无线网络、移动计算、社交网络、网络安全</li></ul>
        <p>主持科研项目</p><ul><li>统计信号处理研究项目</li></ul>
        <b>联系方式</b><p>联系本课题组</p>
        """
        soup = BeautifulSoup(html, 'html.parser')
        data, evidence = profile_fields(soup, {'url': 'https://pku.edu.cn/p'}, name='测试甲')
        self.assertEqual(data['title'], '研究员')
        self.assertEqual(data['major'], '统计学教研室')
        self.assertEqual(data['employer_unit'], '心理与认知科学学院')
        self.assertEqual(data['research_directions'], ['无线网络', '移动计算', '社交网络', '网络安全'])
        self.assertEqual(data['topics'], ['统计信号处理研究项目'])
        self.assertEqual(data['description'], '现任：软件工程与数据技术系副系主任\n2012年获博士学位，现从事统计学习研究。')
        self.assertEqual(evidence['major'][0]['snippet'], '统计学教研室')
        self.assertEqual(evidence['research_directions'][0]['snippet'], '无线网络、移动计算、社交网络、网络安全')
        self.assertNotIn('教师列表', page_text(soup))
        self.assertIsNotNone(soup.select_one('.aside-menu'))

    def test_research_narratives_become_description_with_numbered_topics(self):
        text = ('主要关注神经调控与细胞功能。1、钙信号研究：测量细胞内钙浓度的变化。'
                '2、线粒体功能研究：分析线粒体在信号传导中的作用。')
        html = ('<h1>测试甲</h1><h2>研究兴趣</h2><p>' + text
                + '</p><p>信号处理；生物信息;医学成像，统计学习</p>')
        data, evidence = profile_fields(BeautifulSoup(html, 'html.parser'), {'url': 'https://pku.edu.cn/p'})
        self.assertEqual(data['research_directions'], ['信号处理', '生物信息', '医学成像', '统计学习'])
        self.assertEqual(data['description'], text)
        self.assertEqual(data['topics'], ['钙信号研究', '线粒体功能研究'])
        self.assertEqual(evidence['topics'][0]['snippet'], text)

    def test_title_falls_back_to_name_or_bio_and_header_bio_is_objective(self):
        pages = (
            ('<h1>测试甲</h1><p>长聘副教授</p><p>测试甲，著名研究人员，主要从事人工智能研究。</p>',
             '长聘副教授', '长聘副教授', '人工智能研究'),
            ('<h1>测试甲</h1><h2>个人简介</h2><p>出生于北京。</p><p>现为北京大学特聘研究员。</p>',
             '特聘研究员', '现为北京大学特聘研究员。', '出生于北京。'),
        )
        for html, title, snippet, bio in pages:
            with self.subTest(title=title):
                fields, proofs = profile_fields(BeautifulSoup(html, 'html.parser'), {'url': 'url'}, name='测试甲')
                self.assertEqual(fields['title'], title)
                self.assertEqual(proofs['title'][0]['snippet'], snippet)
                self.assertIn(bio, fields['description'])
                self.assertNotIn('著名', fields['description'])

    def test_long_research_paragraph_is_retained_when_bio_has_many_paragraphs(self):
        narrative = '从事信息检索和数据管理，研究多来源数据的处理问题，主要关注检索算法。'
        html = ('<h2>Biography</h2><p>现任北京大学研究员。</p><p>曾任讲师。</p><p>毕业于北京大学。</p>'
                '<h2>Research Areas</h2><p>' + narrative + '</p>')
        fields, _ = profile_fields(BeautifulSoup(html, 'html.parser'), {'url': 'url'})
        self.assertIn(narrative, fields['description'])
        self.assertEqual(len(fields['description'].splitlines()), 3)
        self.assertEqual(fields['research_directions'], [])
