"""把批次结果渲染成一个自包含 HTML 页面，用于人工复核时快速浏览。

不依赖前端工程、不联网：只读 `<批次>/people/*.json` 与 `<批次>/index.json`，
把字段、证据链接、论文与失败项排成卡片，图片证据按相对路径引用。
"""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any, Dict, List, Sequence

STATUS_LABEL = {
    'done': '已完成', 'manual': '待人工', 'empty': '未采到内容',
    'skipped': '闸门拦截', 'running': '进行中',
}
BASIS_LABEL = {
    'official_linked': '官网标注', 'search_verified': '搜索核实',
    'scholar_fallback': '学术档案', 'manual': '人工录入',
}


def _e(value: Any) -> str:
    return html.escape(str(value if value is not None else ''))


def _link(url: str, text: str = None) -> str:
    if not url:
        return '<span class="muted">—</span>'
    return '<a href="%s" target="_blank" rel="noreferrer">%s</a>' % (_e(url), _e(text or url))


def _field(label: str, value: Any) -> str:
    if not value:
        return ''
    return '<div class="row"><span class="k">%s</span><span class="v">%s</span></div>' % (
        _e(label), _e(value))


def _evidence(items: Sequence[Dict[str, Any]]) -> str:
    if not items:
        return ''
    rows = []
    for item in items:
        method = item.get('method') or ''
        snippet = (item.get('snippet') or '')[:160]
        images = ''.join(
            '<img src="%s" alt="证据图片">' % _e(path) for path in (item.get('image_artifacts') or [])
        )
        rows.append(
            '<li><a href="%s" target="_blank" rel="noreferrer">%s</a>'
            '<span class="tag">%s</span><div class="snippet">%s</div>%s</li>'
            % (_e(item.get('url') or ''), _e(item.get('url') or '（无地址）'), _e(method),
               _e(snippet), images))
    return '<details><summary>证据（%d）</summary><ul class="ev">%s</ul></details>' % (
        len(items), ''.join(rows))


def _papers(title: str, papers: Sequence[Dict[str, Any]]) -> str:
    if not papers:
        return ''
    rows = ''.join(
        '<li>%s <span class="year">%s</span></li>' % (
            _link(paper.get('url'), paper.get('title')), _e(paper.get('year') or ''))
        for paper in papers[:12])
    more = '' if len(papers) <= 12 else '<p class="muted">另有 %d 篇未展开</p>' % (len(papers) - 12)
    return '<details><summary>%s（%d）</summary><ol class="papers">%s</ol>%s</details>' % (
        _e(title), len(papers), rows, more)


def _failures(items: Sequence[Dict[str, Any]]) -> str:
    if not items:
        return ''
    rows = ''.join('<li><code>%s</code> %s</li>' % (_e(item.get('error_type')),
                                                   _link(item.get('url') or '')) for item in items)
    return '<details class="fail"><summary>待处理（%d）</summary><ul>%s</ul></details>' % (len(items), rows)


def _card(person: Dict[str, Any]) -> str:
    status = person.get('status', '')
    homepage = person.get('homepage') or {}
    email = person.get('email') or {}
    evidence_all = (
        (person.get('title') or {}).get('evidence', [])
        + (person.get('research_directions') or {}).get('evidence', [])
        + (person.get('description') or {}).get('evidence', [])
        + email.get('evidence', [])
        + (person.get('phone') or {}).get('evidence', [])
        + (person.get('office') or {}).get('evidence', [])
        + homepage.get('evidence', [])
    )
    directions = '、'.join((person.get('research_directions') or {}).get('values') or [])
    papers_home = person.get('papers_from_homepage') or []
    papers_index = person.get('papers_from_index') or []

    body = ''.join([
        _field('职称', (person.get('title') or {}).get('value')),
        _field('招生依托单位' if person.get('unit_role') == 'admissions_host' else '任职单位',
               person.get('unit')),
        _field('研究方向', directions),
        _field('简介', (person.get('description') or {}).get('value')),
        '<div class="row"><span class="k">邮箱</span><span class="v">%s</span></div>' % (
            _e(email.get('value')) if email.get('value') else '<span class="muted">未查到</span>'),
        _field('办公电话', (person.get('phone') or {}).get('value')),
        _field('办公室', (person.get('office') or {}).get('value')),
        '<div class="row"><span class="k">个人主页</span><span class="v">%s %s</span></div>' % (
            _link(homepage.get('url')),
            '<span class="tag">%s</span>' % _e(BASIS_LABEL.get(homepage.get('basis'), homepage.get('basis') or ''))
            if homepage.get('basis') else ''),
    ])

    return """
<article class="card %(status)s">
  <header>
    <h3>%(name)s</h3>
    <span class="badge %(status)s">%(status_label)s</span>
  </header>
  <div class="body">%(body)s</div>
  <div class="extras">
    %(papers)s
    %(evidence)s
    %(failures)s
  </div>
</article>""" % {
        'status': _e(status),
        'name': _e(person.get('name')),
        'status_label': _e(STATUS_LABEL.get(status, status)),
        'body': body,
        'papers': _papers('论文（页面来源）', papers_home) + _papers('论文（索引来源）', papers_index),
        'evidence': _evidence(evidence_all),
        'failures': _failures(person.get('failures') or []),
    }


CSS = """
:root { color-scheme: light dark; }
body { font: 14px/1.6 -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif;
       margin: 0; padding: 32px; background: #f6f7f9; color: #1c1e21; }
h1 { font-size: 22px; margin: 0 0 4px; }
h2 { font-size: 16px; margin: 32px 0 12px; }
.sub { color: #6b7280; margin-bottom: 20px; }
table.stats { border-collapse: collapse; margin-bottom: 8px; }
table.stats td { padding: 4px 16px 4px 0; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(380px, 1fr)); gap: 16px; }
.card { background: #fff; border: 1px solid #e5e7eb; border-radius: 10px; padding: 14px 16px; }
.card header { display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px; }
.card h3 { margin: 0; font-size: 16px; }
.badge { font-size: 12px; padding: 2px 8px; border-radius: 999px; background: #eef2ff; color: #4338ca; }
.badge.manual, .badge.empty { background: #fef3c7; color: #92400e; }
.badge.skipped { background: #e5e7eb; color: #4b5563; }
.row { display: flex; gap: 8px; margin: 2px 0; }
.k { color: #6b7280; min-width: 68px; flex: none; }
.v { word-break: break-all; }
.muted { color: #9ca3af; }
.tag { font-size: 11px; color: #6b7280; margin-left: 6px; }
details { margin-top: 8px; }
summary { cursor: pointer; color: #4338ca; font-size: 13px; }
ul.ev, ol.papers { padding-left: 18px; margin: 6px 0; }
ul.ev li { margin-bottom: 6px; word-break: break-all; }
.snippet { color: #4b5563; font-size: 12px; }
ul.ev img { display: block; max-height: 40px; margin-top: 4px; border: 1px solid #e5e7eb; }
details.fail summary { color: #b45309; }
a { color: #1d4ed8; text-decoration: none; }
a:hover { text-decoration: underline; }
@media (prefers-color-scheme: dark) {
  body { background: #111317; color: #e5e7eb; }
  .card { background: #1a1d23; border-color: #2b2f38; }
  .k, .sub, .tag, .snippet, .muted { color: #9ca3af; }
  .badge { background: #312e81; color: #c7d2fe; }
  a { color: #93c5fd; }
}
"""


def render(batch: Path, output: Path = None) -> Path:
    batch = Path(batch)
    index_path = batch / 'index.json'
    index = json.loads(index_path.read_text(encoding='utf-8')) if index_path.exists() else {}
    people: List[Dict[str, Any]] = [
        json.loads(path.read_text(encoding='utf-8'))
        for path in sorted((batch / 'people').glob('*.json'))
    ]

    counts: Dict[str, int] = {}
    for person in people:
        counts[person.get('status', '')] = counts.get(person.get('status', ''), 0) + 1
    merge = index.get('merge') or {}
    stats = [
        ('目录记录', len(people)),
        ('自然人', merge.get('natural_count', len(people))),
        ('已完成', counts.get('done', 0)),
        ('待人工', counts.get('manual', 0)),
        ('未采到', counts.get('empty', 0)),
        ('闸门拦截', counts.get('skipped', 0)),
        ('模型调用', index.get('model_calls', 0)),
    ]
    stats_html = ''.join('<tr><td class="k">%s</td><td><strong>%s</strong></td></tr>' % (_e(k), _e(v))
                         for k, v in stats)

    acceptance_path = batch / 'acceptance.json'
    if acceptance_path.exists():
        verdict = json.loads(acceptance_path.read_text(encoding='utf-8')).get('verdict')
        stats_html += '<tr><td class="k">门槛判定</td><td><strong>%s</strong></td></tr>' % _e(verdict)

    body = """
<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>导师资料补全批次预览</title><style>%(style)s</style></head><body>
<h1>导师资料补全批次预览</h1>
<div class="sub">%(generated)s · %(scope)s</div>
<table class="stats">%(stats)s</table>
<h2>人物（%(count)d）</h2>
<div class="grid">%(cards)s</div>
</body></html>""" % {
        'style': CSS,
        'generated': _e(index.get('generated_at') or ''),
        'scope': _e(index.get('scope') or ''),
        'stats': stats_html,
        'count': len(people),
        'cards': ''.join(_card(person) for person in people),
    }
    target = Path(output) if output else batch / 'preview.html'
    target.write_text(body, encoding='utf-8')
    return target


def main(argv=None) -> int:
    import argparse
    parser = argparse.ArgumentParser(description='把批次结果渲染成 HTML 预览')
    parser.add_argument('--batch', required=True)
    parser.add_argument('--output')
    args = parser.parse_args(argv)
    target = render(Path(args.batch), Path(args.output) if args.output else None)
    print('已生成 %s' % target)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
