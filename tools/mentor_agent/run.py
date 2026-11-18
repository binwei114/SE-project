"""按人执行的补全流程与批次编排。

每个人是一个独立工作单元：读条目页 → 相关性闸门 → 规则抽取 → 主页发现 → 论文补全 →
落盘。批次只负责调度、续跑与汇总，任何人失败都不影响其他人物。
"""

from __future__ import annotations

import json
import os
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence
from urllib.parse import urlsplit

from tools.mentor_collector.extract import page_text, profile_fields
from tools.mentor_collector.fetch import FetchError, Fetcher
from tools.mentor_collector.images import restore_images

from . import acceptance, deep, discover, fields, gate, merge, overrides, papers, report, search_providers
from . import result as result_mod
from .gateway import Budget, BudgetExhausted, Gateway

CST = timezone(timedelta(hours=8))


class SharedFetcher:
    """同站串行、跨站并行的限速包装；遇到 429/403 自动加罚等待。"""

    def __init__(self, fetcher, jitter: float = 0.3):
        self._fetcher = fetcher
        self._jitter = jitter
        self._locks: Dict[str, threading.Lock] = {}
        self._guard = threading.Lock()
        self._penalty = 0.0

    def __call__(self, url):
        host = urlsplit(url).netloc
        with self._guard:
            lock = self._locks.setdefault(host, threading.Lock())
        with lock:
            if self._penalty:
                time.sleep(min(self._penalty, 5.0))
            if self._jitter:
                time.sleep(random.uniform(0, self._jitter))
            try:
                return self._fetcher(url)
            except FetchError as error:
                if str(error.status) in ('http_429', 'access_denied'):
                    with self._guard:
                        self._penalty = min(self._penalty + 0.5, 5.0)
                raise


def _now() -> str:
    return datetime.now(CST).isoformat(timespec='seconds')


def _emails(person: Dict[str, Any]) -> List[str]:
    email = (person.get('email') or {}).get('value')
    return [email] if email else []


def _dedupe(items: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen, out = set(), []
    for item in items:
        key = (item.get('title') or '').strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out


def _extract(person: Dict[str, Any], page: Dict[str, Any], ctx, gateway, fill_only: bool = False) -> None:
    if page.get('soup') is not None:
        base = {'url': page['url'], 'collected_at': ctx.now}
        base = restore_images(page['soup'], base, fetcher=ctx.fetcher, output=ctx.output,
                              model=gateway, failures=person['failures'])
        fields_map, proofs = profile_fields(page['soup'], base)
        # 图片里的邮箱是在 restore_images 里被替换成文字的，必须重新取文本，
        # 否则用的还是替换前的 page['text']，图片邮箱会整个丢掉。
        refreshed = page_text(page['soup'])
        fields.apply(person, fields_map, proofs, fill_only=fill_only,
                     text=refreshed, url=page['url'], collected_at=ctx.now)
    fields.contacts(person, page['text'], page['url'], ctx.now)
    if page.get('basis') and page['basis'] != 'static':
        result_mod.trace(person, 'access_ladder', page['basis'])


def process_one(sample: Dict[str, Any], ctx) -> Dict[str, Any]:
    person = result_mod.new_person(sample)
    person['status'] = 'running'
    gateway = ctx.make_gateway() if ctx.make_gateway else None
    searcher = ctx.make_searcher(gateway) if ctx.make_searcher else None
    entry_page = None
    exhausted = False

    try:
        if person['entry_url']:
            try:
                entry_page = deep.deep_read(person['entry_url'], fetcher=ctx.fetcher, gateway=gateway)
                result_mod.trace(person, 'entry_page', entry_page['url'])
            except FetchError as error:
                result_mod.failure(person, person['entry_url'], error.status)
                result_mod.trace(person, 'entry_page_failed', error.status)

        person['gate'] = gate.evaluate(entry_page['text'] if entry_page else None, person['entry_url'])
        if person['gate']['status'] == 'reject':
            person['status'] = 'skipped'
            return person

        if entry_page:
            _extract(person, entry_page, ctx, gateway)

        found = discover.discover(
            person, entry_page, fetcher=ctx.fetcher, searcher=searcher, gateway=gateway,
            known_emails=_emails(person), entry_url=person['entry_url'],
            max_candidates=ctx.max_candidates, english=ctx.english)
        if found['homepage']:
            home = found['homepage']
            person['homepage'] = {'url': home['url'], 'basis': home['basis'],
                                  'tier': home['tier'], 'evidence': [home['evidence']]}
            home_page = home.get('page')
        else:
            home_page = None
        person['homepage_candidates'] = found['candidates']
        person['failures'].extend(found['failures'])

        # 没有条目页的人（如软微 167 条）只能从个人主页补字段，已有字段不覆盖。
        if home_page is not None and _needs_more(person):
            _extract(person, home_page, ctx, gateway, fill_only=True)
            result_mod.trace(person, 'homepage_fields', person['homepage']['url'])

        collected: List[Dict[str, Any]] = []
        if entry_page:
            collected.extend(papers.from_page(entry_page))
        if home_page:
            collected.extend(papers.from_page(home_page))
        person['papers_from_homepage'] = _dedupe(collected)

        index_papers: List[Dict[str, Any]] = []
        if ctx.openalex:
            try:
                data = papers.from_openalex(person['name'], person['unit'], opener=ctx.opener)
                index_papers = data['papers']
                result_mod.trace(person, 'openalex',
                                 data['identity'] or ('author:' + data['author_id'] if data['author_id'] else 'not_found'))
            except BudgetExhausted:
                raise
            except Exception as error:
                result_mod.failure(person, None, 'openalex_' + type(error).__name__)
        person['papers_from_index'] = index_papers

        person['paper_scope'] = _scope(person)
    except BudgetExhausted:
        exhausted = True
        result_mod.failure(person, None, 'budget_exhausted')
        result_mod.trace(person, 'budget_exhausted')
    except Exception as error:  # 单人异常不拖垮整批
        result_mod.failure(person, None, 'agent_' + type(error).__name__)
        result_mod.trace(person, 'exception', '%s: %s' % (type(error).__name__, error))

    if gateway is not None:
        person['model_calls'] = gateway.budget.used
        person['model_usage'] = list(gateway.usage)
        if getattr(gateway.budget, 'exhausted', False):
            exhausted = True
            if not any(f.get('error_type') == 'budget_exhausted' for f in person['failures']):
                result_mod.failure(person, None, 'budget_exhausted')

    overrides.attach(person, ctx.overrides_dir, ctx.override_state)

    if person['status'] == 'running':
        blocking = [f for f in person['failures'] if not str(f.get('error_type', '')).startswith('openalex_')]
        if exhausted or (blocking and not _has_content(person)):
            person['status'] = 'manual'
        elif not _has_content(person):
            person['status'] = 'empty'
        else:
            person['status'] = 'done'
    return person


def _scope(person: Dict[str, Any]) -> Optional[str]:
    home = len(person['papers_from_homepage'])
    index = len(person['papers_from_index'])
    if not home and not index:
        return None
    parts = []
    if home:
        parts.append('来源页面列出 %d 篇' % home)
    if index:
        parts.append('OpenAlex 按被引补全 %d 篇' % index)
    return '；'.join(parts) + '；不代表完整发表记录'


def _needs_more(person: Dict[str, Any]) -> bool:
    return not (person['title']['value'] and person['research_directions']['values']
                and person['email']['value'])


def _has_content(person: Dict[str, Any]) -> bool:
    return any([
        person['title']['value'], person['research_directions']['values'],
        person['homepage']['url'], person['email']['value'],
        person['papers_from_homepage'], person['papers_from_index'],
    ])


def run_batch(manifest: Dict[str, Any], output: str, *, budget: int = 10, workers: int = 4,
              fetcher=None, make_gateway=None, openalex: bool = True, resume: bool = True,
              limit: Optional[int] = None, opener=None, now: Optional[str] = None,
              retry_failed: bool = False, make_searcher=None,
              max_candidates: int = 4, retry_network: bool = False,
              english: bool = True) -> Dict[str, Any]:
    output_path = Path(output)
    people_dir = output_path / 'people'
    people_dir.mkdir(parents=True, exist_ok=True)
    (output_path / 'evidence').mkdir(parents=True, exist_ok=True)
    ctx = type('Ctx', (), {})()
    ctx.fetcher = SharedFetcher(fetcher or Fetcher(delay=1.0))
    ctx.output = output_path
    ctx.make_gateway = make_gateway
    ctx.make_searcher = make_searcher
    ctx.max_candidates = max_candidates
    ctx.english = english
    ctx.openalex = openalex
    ctx.opener = opener
    ctx.now = now or _now()
    ctx.overrides_dir = output_path / 'manual_overrides'
    ctx.overrides_dir.mkdir(parents=True, exist_ok=True)
    state_path = output_path / 'override_state.json'
    ctx.override_state = {}
    if state_path.exists():
        try:
            ctx.override_state = json.loads(state_path.read_text(encoding='utf-8'))
        except ValueError:
            ctx.override_state = {}
    index_path = output_path / 'index.json'
    previous = None
    if index_path.exists():
        try:
            previous = json.loads(index_path.read_text(encoding='utf-8'))
        except ValueError:
            previous = None
    demo_before = {name: os.path.getmtime(name) for name in acceptance.DEMO_FILES if os.path.exists(name)}

    samples = list(manifest.get('people', []))
    if limit:
        samples = samples[:limit]

    def task(sample):
        path = people_dir / (result_mod.slug(sample['sample_id']) + '.json')
        override_path = overrides.path_for(ctx.overrides_dir, sample['sample_id'])
        if resume and path.exists():
            try:
                previous = result_mod.load(str(path))
                stale_override = (override_path.exists()
                                  and override_path.stat().st_mtime > path.stat().st_mtime)
                status = previous.get('status')
                finished = status in ('done', 'manual', 'skipped', 'empty') and not stale_override
                if retry_network:
                    # 只重跑有网络类失败的记录；其余保持原样
                    if finished and not _network_failed(previous):
                        return previous
                elif retry_failed:
                    if status not in ('manual', 'empty'):
                        return previous
                elif finished:
                    return previous
            except Exception:
                pass
        person = process_one(sample, ctx)
        result_mod.save(person, str(path))
        return person

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        people = list(pool.map(task, samples))

    state_path.write_text(json.dumps(ctx.override_state, ensure_ascii=False, indent=2) + '\n',
                          encoding='utf-8')

    index = {
        'schema_version': 1,
        'generated_at': ctx.now,
        'scope': manifest.get('scope'),
        'sample_count': len(people),
        'status_counts': _counts(people),
        'model_calls': sum(p.get('model_calls', 0) for p in people),
        'people': [_summary(p) for p in people],
    }
    index['merge'] = merge.merge(people)
    with open(output_path / 'index.json', 'w', encoding='utf-8') as handle:
        json.dump(index, handle, ensure_ascii=False, indent=2)
        handle.write('\n')
    report.write(people, output_path, index)
    acceptance.evaluate(people, output_path, index, demo_before=demo_before, previous=previous)
    return index


NETWORK_ERRORS = frozenset((
    'robots_unavailable', 'network_error', 'http_412', 'http_429', 'http_410',
    'access_denied', 'agent_TimeoutError', 'agent_Timeout', 'http_503', 'http_502',
))


def _network_failed(person: Dict[str, Any]) -> bool:
    """只有"网络/访问被拦"这类失败值得在网络环境变化后重试。"""
    return any(item.get('error_type') in NETWORK_ERRORS for item in person.get('failures') or [])


def _counts(people: Sequence[Dict[str, Any]]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for person in people:
        counts[person['status']] = counts.get(person['status'], 0) + 1
    return counts


def _summary(person: Dict[str, Any]) -> Dict[str, Any]:
    return {
        'sample_id': person['sample_id'],
        'name': person['name'],
        'unit': person['unit'],
        'status': person['status'],
        'gate': person['gate']['status'],
        'entry_url': person['entry_url'],
        'homepage': person['homepage']['url'],
        'homepage_basis': person['homepage']['basis'],
        'email': person['email']['value'],
        'papers_from_homepage': len(person['papers_from_homepage']),
        'papers_from_index': len(person['papers_from_index']),
        'model_calls': person['model_calls'],
        'failures': len(person['failures']),
    }
