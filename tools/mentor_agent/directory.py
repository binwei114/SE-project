"""把批次结果渲染成"名录"页面：一张可搜索、可筛选的导师清单。

与 `preview.py` 的区别：preview 面向逐条复核（证据、失败项、候选），本模块面向浏览，
只呈现名录需要的字段，并支持按学院/状态/关键词过滤。
"""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any, Dict, List

STATUS_LABEL = {
    'done': '已完成', 'manual': '待人工', 'empty': '未采到',
    'skipped': '闸门拦截', 'running': '进行中',
}
BASIS_LABEL = {
    'official_linked': '官网标注', 'search_verified': '搜索核实',
    'scholar_fallback': '学术档案', 'manual': '人工',
}


def _e(value: Any) -> str:
    return html.escape(str(value if value is not None else ''))


def _row(person: Dict[str, Any]) -> Dict[str, Any]:
    homepage = person.get('homepage') or {}
    email = (person.get('email') or {}).get('value')
    directions = (person.get('research_directions') or {}).get('values') or []
    return {
        'name': person.get('name') or '',
        'unit': person.get('unit') or '',
        'unit_role': person.get('unit_role') or 'employer',
        'title': (person.get('title') or {}).get('value') or '',
        'directions': '、'.join(directions),
        'email': email or '',
        'homepage': homepage.get('url') or '',
        'basis': BASIS_LABEL.get(homepage.get('basis'), ''),
        'papers': len(person.get('papers_from_homepage') or []) + len(person.get('papers_from_index') or []),
        'status': person.get('status') or '',
    }


def _cells(row: Dict[str, Any]) -> str:
    unit = _e(row['unit']) + ('<span class="badge">招生</span>' if row['unit_role'] == 'admissions_host' else '')
    email = ('<a href="mailto:%s">%s</a>' % (_e(row['email']), _e(row['email']))) if row['email'] else '<span class="muted">—</span>'
    homepage = ('<a href="%s" target="_blank" rel="noreferrer">主页</a><span class="tag">%s</span>'
                % (_e(row['homepage']), _e(row['basis']))) if row['homepage'] else '<span class="muted">—</span>'
    return ''.join([
        '<tr data-unit="%s" data-status="%s" data-hp="%d" data-email="%d" data-name="%s">' % (
            _e(row['unit']), _e(row['status']), 1 if row['homepage'] else 0,
            1 if row['email'] else 0, _e(row['name'])),
        '<td class="name">%s</td>' % _e(row['name']),
        '<td class="unit">%s</td>' % unit,
        '<td>%s</td>' % _e(row['title']),
        '<td class="dir">%s</td>' % _e(row['directions']),
        '<td>%s</td>' % email,
        '<td>%s</td>' % homepage,
        '<td class="num">%d</td>' % row['papers'],
        '<td><span class="status %s">%s</span></td>' % (_e(row['status']), _e(STATUS_LABEL.get(row['status'], row['status']))),
        '</tr>',
    ])


CSS = """
:root { color-scheme: light dark; }
* { box-sizing: border-box; }
body { margin: 0; padding: 28px 32px; font: 13px/1.6 -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif;
       background: #f6f7f9; color: #1c1e21; }
h1 { font-size: 20px; margin: 0 0 4px; }
.sub { color: #6b7280; margin-bottom: 18px; }
.toolbar { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-bottom: 14px; }
input[type=search], select { padding: 6px 10px; border: 1px solid #d1d5db; border-radius: 6px;
       background: #fff; color: inherit; font: inherit; }
input[type=search] { width: 220px; }
label.check { display: inline-flex; gap: 6px; align-items: center; color: #4b5563; }
.count { margin-left: auto; color: #6b7280; }
table { width: 100%; border-collapse: collapse; background: #fff; border: 1px solid #e5e7eb; border-radius: 8px; overflow: hidden; }
thead th { position: sticky; top: 0; background: #f9fafb; text-align: left; font-weight: 600; font-size: 12px;
       color: #374151; padding: 8px 10px; border-bottom: 1px solid #e5e7eb; cursor: pointer; user-select: none; white-space: nowrap; }
tbody td { padding: 7px 10px; border-bottom: 1px solid #f1f2f4; vertical-align: top; }
tbody tr:hover { background: #f8fafc; }
td.name { font-weight: 600; white-space: nowrap; }
td.unit { white-space: nowrap; }
td.dir { color: #4b5563; max-width: 360px; }
td.num { text-align: right; font-variant-numeric: tabular-nums; }
a { color: #1d4ed8; text-decoration: none; }
a:hover { text-decoration: underline; }
.muted { color: #9ca3af; }
.tag { font-size: 11px; color: #9ca3af; margin-left: 4px; }
.badge { font-size: 10px; padding: 0 5px; border-radius: 999px; background: #fef3c7; color: #92400e; margin-left: 4px; }
.status { font-size: 11px; padding: 1px 7px; border-radius: 999px; background: #eef2ff; color: #4338ca; white-space: nowrap; }
.status.manual, .status.empty { background: #fef3c7; color: #92400e; }
.status.skipped { background: #e5e7eb; color: #4b5563; }
@media (prefers-color-scheme: dark) {
  body { background: #111317; color: #e5e7eb; }
  input[type=search], select { background: #1a1d23; border-color: #2b2f38; }
  table { background: #16181d; border-color: #2b2f38; }
  thead th { background: #1a1d23; color: #cbd5e1; border-color: #2b2f38; }
  tbody td { border-color: #23262d; }
  tbody tr:hover { background: #1c1f26; }
  td.dir, label.check { color: #9ca3af; }
  a { color: #93c5fd; }
}
"""

SCRIPT = """
const q = document.getElementById('q');
const unit = document.getElementById('unit');
const status = document.getElementById('status');
const onlyHp = document.getElementById('only-hp');
const onlyMail = document.getElementById('only-mail');
const count = document.getElementById('count');
const rows = Array.from(document.querySelectorAll('tbody tr'));

function apply() {
  const text = (q.value || '').trim().toLowerCase();
  let shown = 0;
  for (const row of rows) {
    let ok = true;
    if (unit.value && row.dataset.unit !== unit.value) ok = false;
    if (status.value && row.dataset.status !== status.value) ok = false;
    if (onlyHp.checked && row.dataset.hp !== '1') ok = false;
    if (onlyMail.checked && row.dataset.email !== '1') ok = false;
    if (text && !(row.dataset.name.toLowerCase().includes(text) || row.textContent.toLowerCase().includes(text))) ok = false;
    row.style.display = ok ? '' : 'none';
    if (ok) shown++;
  }
  count.textContent = shown + ' / ' + rows.length + ' 条';
}
[q, unit, status, onlyHp, onlyMail].forEach(el => el.addEventListener('input', apply));

document.querySelectorAll('thead th').forEach((th, index) => {
  let asc = true;
  th.addEventListener('click', () => {
    const tbody = document.querySelector('tbody');
    const sorted = rows.slice().sort((a, b) => {
      const av = a.children[index].textContent.trim();
      const bv = b.children[index].textContent.trim();
      const an = parseFloat(av), bn = parseFloat(bv);
      const cmp = (!isNaN(an) && !isNaN(bn)) ? an - bn : av.localeCompare(bv, 'zh');
      return asc ? cmp : -cmp;
    });
    rows.sort((a, b) => sorted.indexOf(a) - sorted.indexOf(b));
    sorted.forEach(r => tbody.appendChild(r));
    asc = !asc;
  });
});
apply();
"""


def render(batch: Path, output: Path = None) -> Path:
    batch = Path(batch)
    index_path = batch / 'index.json'
    index = json.loads(index_path.read_text(encoding='utf-8')) if index_path.exists() else {}
    people = [json.loads(path.read_text(encoding='utf-8'))
              for path in sorted((batch / 'people').glob('*.json'))]
    rows = [_row(person) for person in people]

    units = sorted({row['unit'] for row in rows if row['unit']})
    statuses = sorted({row['status'] for row in rows if row['status']})
    with_home = sum(1 for row in rows if row['homepage'])
    with_email = sum(1 for row in rows if row['email'])
    natural = (index.get('merge') or {}).get('natural_count', len(rows))

    unit_options = ''.join('<option value="%s">%s</option>' % (_e(u), _e(u)) for u in units)
    status_options = ''.join('<option value="%s">%s</option>' % (_e(s), _e(STATUS_LABEL.get(s, s)))
                             for s in statuses)

    body = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>导师名录</title><style>%(css)s</style></head>
<body>
<h1>导师名录</h1>
<div class="sub">%(generated)s · 目录记录 %(records)d 条，归并后 %(natural)d 人 · 主页 %(home)d · 邮箱 %(email)d</div>
<div class="toolbar">
  <input id="q" type="search" placeholder="搜索姓名、方向、单位…">
  <select id="unit"><option value="">全部学院</option>%(unit_options)s</select>
  <select id="status"><option value="">全部状态</option>%(status_options)s</select>
  <label class="check"><input id="only-hp" type="checkbox"> 仅有主页</label>
  <label class="check"><input id="only-mail" type="checkbox"> 仅有邮箱</label>
  <span class="count" id="count"></span>
</div>
<table>
<thead><tr>
  <th>姓名</th><th>单位</th><th>职称</th><th>研究方向</th><th>邮箱</th><th>主页</th><th>论文</th><th>状态</th>
</tr></thead>
<tbody>%(rows)s</tbody>
</table>
<script>%(script)s</script>
</body></html>""" % {
        'css': CSS,
        'script': SCRIPT,
        'generated': _e(index.get('generated_at') or ''),
        'records': len(rows),
        'natural': natural,
        'home': with_home,
        'email': with_email,
        'unit_options': unit_options,
        'status_options': status_options,
        'rows': ''.join(_cells(row) for row in rows),
    }
    target = Path(output) if output else batch / 'directory.html'
    target.write_text(body, encoding='utf-8')
    return target


def main(argv=None) -> int:
    import argparse
    parser = argparse.ArgumentParser(description='把批次结果渲染成可搜索的导师名录')
    parser.add_argument('--batch', required=True)
    parser.add_argument('--output')
    args = parser.parse_args(argv)
    print('已生成 %s' % render(Path(args.batch), Path(args.output) if args.output else None))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
