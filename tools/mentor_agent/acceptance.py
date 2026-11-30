"""批次验收：6 条硬门槛自动判定 + 软指标计算。

硬门槛任一条不通过，整批不通过。软指标需要人工核对，这里只算出数值与是否达到阈值，
不代替复核。
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Sequence

from . import result as result_mod

SECRET = re.compile(r'(Bearer\s+[A-Za-z0-9._-]{20,}|sk-[A-Za-z0-9]{20,}|API_KEY\s*=\s*\S{10,})')


def _scan_secrets(output: Path) -> List[str]:
    hits = []
    for path in output.rglob('*'):
        if not path.is_file() or path.suffix in ('.png', '.jpg', '.jpeg', '.pdf', '.webp', '.gif'):
            continue
        try:
            text = path.read_text(encoding='utf-8', errors='replace')
        except OSError:
            continue
        if SECRET.search(text):
            hits.append(str(path.relative_to(output)))
    return hits


def _demo_gate(demo_before):
    if not demo_before:
        return {'pass': None, 'detail': '未找到演示库文件，跳过'}
    changed = [name for name, mtime in demo_before.items()
               if not os.path.exists(name) or os.path.getmtime(name) != mtime]
    return {'pass': not changed, 'detail': changed}


def _rerun_gate(people, previous):
    if not previous:
        return {'pass': None, 'detail': '首个批次，无上一批次可比；重跑同一批后再判定'}
    before = {p.get('sample_id'): _summary_key(p) for p in previous.get('people', [])}
    changed = []
    for person in people:
        old = before.get(person.get('sample_id'))
        if old is not None and old != _summary_key(person):
            changed.append(person.get('sample_id'))
    return {'pass': not changed, 'detail': changed}


def _rate(numerator: int, denominator: int):
    if denominator == 0:
        return None
    return round(numerator / denominator, 3)


DEMO_FILES = ('frontend/mentors/pilot.ts', 'frontend/mentors/entrances.json')


def _summary_key(person: Dict[str, Any]):
    homepage = person.get('homepage')
    email = person.get('email')
    home_papers = person.get('papers_from_homepage')
    index_papers = person.get('papers_from_index')
    return (
        person.get('name'),
        homepage.get('url') if isinstance(homepage, dict) else homepage,
        email.get('value') if isinstance(email, dict) else email,
        home_papers if isinstance(home_papers, int) else len(home_papers or []),
        index_papers if isinstance(index_papers, int) else len(index_papers or []),
        person.get('status'),
    )


def evaluate(people: Sequence[Dict[str, Any]], output: Path, index: Dict[str, Any], *,
             demo_before=None, previous=None) -> Dict[str, Any]:
    evidence_problems = {p['sample_id']: result_mod.validate(p) for p in people if result_mod.validate(p)}
    silent = [p['sample_id'] for p in people
              if p['status'] in ('manual', 'failed') and not p['failures']]
    secrets = _scan_secrets(output)

    with_entry = [p for p in people if p['entry_url']]
    no_entry = [p for p in people if not p['entry_url']]
    homepage_with_entry = [p for p in with_entry if p['homepage']['url']]
    homepage_no_entry = [p for p in no_entry if p['homepage']['url']]
    emails = [p for p in people if p['email']['value']]
    manual = [p for p in people if p['status'] != 'done']

    gates = {
        'G1_字段都有证据': {'pass': not evidence_problems, 'detail': evidence_problems},
        'G2_无无据字段': {'pass': not evidence_problems, 'detail': '与 G1 同源：邮箱／论文／主页都在必证字段内'},
        'G3_失败不静默': {'pass': not silent, 'detail': silent},
        'G4_输出无密钥': {'pass': not secrets, 'detail': secrets},
        'G5_演示库未改': _demo_gate(demo_before),
        'G6_重跑无差异': _rerun_gate(people, previous),
    }

    metrics = {
        '有官网页者主页命中率': {'value': _rate(len(homepage_with_entry), len(with_entry)),
                       'target': 0.82, 'direction': 'min',
                       'n': '%d/%d' % (len(homepage_with_entry), len(with_entry))},
        '无链接者主页命中数': {'value': len(homepage_no_entry), 'target': 1, 'direction': 'min',
                        'n': '%d/%d' % (len(homepage_no_entry), len(no_entry))},
        '邮箱覆盖率': {'value': _rate(len(emails), len(people)), 'target': 0.70, 'direction': 'min',
                  'n': '%d/%d' % (len(emails), len(people))},
        '无需人工介入率': {'value': _rate(len(people) - len(manual), len(people)), 'target': 0.50,
                    'direction': 'min', 'n': '%d/%d' % (len(people) - len(manual), len(people))},
        '模型调用总数': {'value': index.get('model_calls'), 'target': 200, 'direction': 'max',
                   'n': '上限 20×10'}, 
    }

    passed = [name for name, gate in gates.items() if gate['pass'] is True]
    failed = [name for name, gate in gates.items() if gate['pass'] is False]
    pending = [name for name, gate in gates.items() if gate['pass'] is None]

    def _hit(item):
        if item['value'] is None:
            return None
        if item.get('direction') == 'max':
            return item['value'] <= item['target']
        return item['value'] >= item['target']

    soft = {name: _hit(item) for name, item in metrics.items()}
    if not people:
        verdict = 'pending'
    elif failed:
        verdict = 'fail'
    elif any(value is False for value in soft.values()):
        verdict = 'below_target'
    else:
        verdict = 'pass'
    report = {
        'verdict': verdict,
        'hard_gates': gates,
        'passed': passed,
        'failed': failed,
        'pending': pending,
        'metrics': metrics,
        'threshold_hits': soft,
    }
    (output / 'acceptance.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n',
                                            encoding='utf-8')
    return report
