"""Human-review view of the same candidate batch, without a publishing step."""
import json
from collections import Counter


def _cell(value):
    if value is None or value == [] or value == '':
        return '未提供'
    if isinstance(value, list):
        value = '；'.join(str(v) for v in value)
    return str(value).replace('|', '\\|').replace('\n', ' ')


def write_report(result, output):
    batch, people = result['batch'], result['people']
    units = Counter(unit for p in people for unit in p['affiliations'])
    retained = {c['person_id'] for c in result['changes'] if c['kind'] in ('retained_unchecked', 'possibly_removed')}
    text = ['# 导师采集复核报告', '', '状态：待另一人独立复核；机器采集不代表已发布。',
            '批次：' + batch['id'], '时间：' + batch['collected_at'], '采集人：' + batch['collector'], '',
            '## 实际样本覆盖', '',
            '- 本次成功读取人物：%s；沿用旧人物：%s；累计候选：%s。' % (len(people) - len(retained), len(retained), len(people)),
            '- 独立复核通过：0；失败／待处理事项：%s。' % len(result['failures']),
            '- 所属单位分布（跨单位会重复计数）：' + json.dumps(units, ensure_ascii=False),
            '- 来源材料类型：' + json.dumps(Counter(p['artifact'].rsplit('.', 1)[-1] for p in result['sources'].values() if p.get('artifact')), ensure_ascii=False),
            '- 模型调用：%s；tokens：%s；实际价格未核实。' % (len(result['model_usage']), sum(u['usage'].get('total_tokens', 0) for u in result['model_usage'])),
            '- 仅已出现的页面类型得到本批验证；候选数量不等于 PRD 验收通过数量。', '', '## 候选教师']
    labels = {'name': '姓名', 'title': '职称', 'affiliations': '任职／所属单位', 'major': '专业', 'institute': '所属研究所',
              'research_directions': '研究方向', 'description': '简介', 'topics': '课题', 'email': '邮箱'}
    for person in people:
        text.extend(['', '### ' + _cell(person['name']), '',
                     '人物标识：' + person['id'], '主页：[公开页面](%s)' % person['homepage_url'],
                     '研究相关性：' + person['relevance']['status'],
                     '邮箱状态：' + person['email_status'], '招生状态：' + person['admission_status'],
                     '当前名额未核实；未查到公开信息不代表不招生。', '', '| 字段 | 候选值 | 证据 |', '| --- | --- | --- |'])
        for field, label in labels.items():
            proofs = person.get('evidence', {}).get(field, [])
            links = ['[来源](%s) · [快照](%s)' % (p['url'], p['artifact']) for p in proofs]
            text.append('| %s | %s | %s |' % (label, _cell(person.get(field)), '<br>'.join(links) or '待补充'))
        if person.get('description_kind') == 'model_summary':
            text.append('\n简介为 AI 基于来源整理的候选总结，待独立核实；引文匹配不代表语义已验证。')
        text.extend(['', '官网分类：' + '；'.join(' / '.join(d['category_path']) for d in person['directories'])])
        for admission in person['admissions']:
            text.extend(['', '- 招生层次：%s；年份：%s；状态：%s；招生依托单位：%s；截止：%s。' % (
                ', '.join(admission['levels']), _cell(admission['year']), admission['status'],
                _cell(admission.get('hosting_unit')), _cell(admission.get('deadline'))),
                '  [招生原文](%s) · [证据快照](%s)' % (admission['url'], admission['artifact']),
                '  > ' + _cell(admission['quote'])])
        if person['papers']:
            text.append('\n论文来源：个人主页及已关联的公开论文页面。' if person.get('paper_scope') == 'homepage_and_selected_publication_sources' else '\n论文范围：仅主页及其直接 Publications 链接列出的成果，不代表完整发表数量。')
            for paper in person['papers']:
                title = '[%s](%s)' % (_cell(paper['title']), paper['url']) if paper['url'] else _cell(paper['title']) + '（原文未提供直达链接）'
                text.append('- %s（%s）；[来源](%s)' % (title, _cell(paper['year']), paper['source_url']))
        recognition = []
        for proofs in person.get('evidence', {}).values():
            for proof in proofs:
                for note in proof.get('recognition', []):
                    if note not in recognition:
                        recognition.append(note)
        for note in recognition:
            text.append('- 图片识别待复核：[原图](%s)；结果：%s；不确定：%s。' % (
                note.get('artifact') or note.get('image_url', ''), _cell(note.get('text')), note.get('uncertain', '待核实')))
        if person.get('conflicts'):
            text.extend(['', '字段冲突（待人工裁决）：', '```json', json.dumps(person['conflicts'], ensure_ascii=False, indent=2), '```'])
    for heading, data in [('差异', result['changes']), ('待人工处理', result['failures']), ('模型用量', result['model_usage'])]:
        text.extend(['', '## ' + heading, '', '```json', json.dumps(data, ensure_ascii=False, indent=2), '```'])
    text.extend(['', '## 独立复核记录', '', '复核人：待填写；日期：待填写；结论：待填写。',
                 '逐人核对姓名、单位、相关性、邮箱原图、招生原文与时效；不得由本次采集人自行充当独立复核人。'])
    (output / 'report.md').write_text('\n'.join(text) + '\n', encoding='utf-8')
