"""批次复核报告：每人一行，失败与候选单列，供人工逐项核对。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Sequence


def _cell(value: Any) -> str:
    if value is None or value == '':
        return '—'
    return str(value).replace('|', '\\|').replace('\n', ' ')


def write(people: Sequence[Dict[str, Any]], output: Path, index: Dict[str, Any]) -> None:
    lines: List[str] = []
    lines.append('# 导师资料补全批次报告')
    lines.append('')
    lines.append('- 生成时间：%s' % index.get('generated_at'))
    lines.append('- 范围：%s' % (index.get('scope') or '未声明'))
    lines.append('- 记录数：%d' % index.get('sample_count', len(people)))
    lines.append('- 模型调用次数：%s' % index.get('model_calls'))
    counts = index.get('status_counts') or {}
    lines.append('- 状态：' + '，'.join('%s %d' % (k, v) for k, v in sorted(counts.items())))
    lines.append('')
    lines.append('## 人物')
    lines.append('')
    lines.append('| 姓名 | 单位 | 单位角色 | 状态 | 闸门 | 个人主页 | 主页依据 | 邮箱 | 论文(主页/索引) | 调用 | 失败 |')
    lines.append('| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |')
    for person in people:
        lines.append('| %s | %s | %s | %s | %s | %s | %s | %s | %d/%d | %d | %d |' % (
            _cell(person['name']), _cell(person['unit']),
            '招生依托' if person.get('unit_role') == 'admissions_host' else '任职',
            _cell(person['status']),
            _cell(person['gate']['status']), _cell(person['homepage']['url']),
            _cell(person['homepage']['basis']), _cell(person['email']['value']),
            len(person['papers_from_homepage']), len(person['papers_from_index']),
            person.get('model_calls', 0), len(person['failures'])))
    lines.append('')

    blocked = [p for p in people if p['failures']]
    lines.append('## 待人工处理（%d）' % len(blocked))
    lines.append('')
    lines.append('> `robots_unavailable` 表示 robots.txt 读取失败或站点不可达；两者都按"不得抓取"处理，不绕过。')
    lines.append('')
    if not blocked:
        lines.append('无。')
    for person in blocked:
        lines.append('### %s（%s）' % (person['name'], person['unit']))
        for item in person['failures']:
            lines.append('- `%s`：%s' % (item.get('error_type'), _cell(item.get('url'))))
        lines.append('')

    candidates = [p for p in people if p.get('homepage_candidates')]
    lines.append('## 未采信的主页候选（%d）' % len(candidates))
    lines.append('')
    if not candidates:
        lines.append('无。')
    for person in candidates:
        lines.append('### %s（%s）' % (person['name'], person['unit']))
        for item in person['homepage_candidates']:
            lines.append('- %s — %s（%s）' % (_cell(item.get('url')), item.get('reason'), item.get('basis')))
        lines.append('')

    empty = [p for p in people if p['status'] == 'empty']
    lines.append('## 未采到任何内容（%d）' % len(empty))
    lines.append('')
    if not empty:
        lines.append('无。')
    for person in empty:
        lines.append('- %s（%s）：条目页与搜索都没有可核实的字段' % (person['name'], person['unit']))
    lines.append('')

    rejected = [p for p in people if p['gate']['status'] == 'reject']
    lines.append('## 闸门拦截（%d）' % len(rejected))
    lines.append('')
    if not rejected:
        lines.append('无。')
    for person in rejected:
        lines.append('- %s（%s）' % (person['name'], person['unit']))

    merge = index.get('merge') or {}
    if merge:
        lines.append('')
        lines.append('## 归并')
        lines.append('')
        lines.append('- 目录记录 %s 条，自然人数 %s 人' % (merge.get('record_count'), merge.get('natural_count')))
        for group in merge.get('duplicate_groups') or []:
            lines.append('- 合并：' + '、'.join(group))
        for item in merge.get('merge_evidence') or []:
            lines.append('  - 依据：%s' % '、'.join(item['evidence']))

    (output / 'report.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
