"""Discover official faculty entry links only; no model or publication requests."""
import argparse
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urldefrag, urljoin, urlsplit

from bs4 import BeautifulSoup

from .fetch import Fetcher
from .names import clean_person_name


def _public(url):
    parts = urlsplit(url)
    return parts.scheme in ('https', 'http') and bool(parts.hostname) and not parts.username and not parts.password


def discover(manifest, output, *, fetcher=None):
    output = Path(output)
    (output / 'evidence').mkdir(parents=True, exist_ok=True)
    groups = {}
    for source in manifest['sources']:
        if not _public(source['url']):
            raise ValueError('source must be a public HTTP(S) URL')
        groups.setdefault(source['college_id'], []).append(source)

    def college(sources):
        read = fetcher or Fetcher(timeout=20, retries=1)
        entries, pages, failures = {}, {}, []
        for source in sources:
            pending = [(source['url'], source['category_path'])]
            visited = set()
            while pending and len(visited) < source.get('max_pages', 100):
                url, path = pending.pop(0)
                url = urldefrag(url)[0]
                if url in visited:
                    continue
                visited.add(url)
                try:
                    if url not in pages:
                        response = read(url)
                        artifact = 'evidence/' + hashlib.sha256(response['body']).hexdigest() + '.html'
                        (output / artifact).write_bytes(response['body'])
                        pages[url] = (BeautifulSoup(response['body'], 'html.parser'), response['url'], artifact)
                    soup, final_url, artifact = pages[url]
                    nodes = soup.select(source['person_selector'])
                    if not nodes and not source.get('allow_empty'):
                        raise ValueError('person_selector_empty')
                    for node in nodes:
                        name_node = node.select_one(source['name_selector']) if source.get('name_selector') else node
                        if name_node is None:
                            continue
                        raw_name = ' '.join(name_node.get_text(' ', strip=True).split())
                        name, title_hint = clean_person_name(raw_name)
                        if not name:
                            continue
                        anchor = node.select_one(source['link_selector']) if source.get('link_selector') else node
                        href = anchor.get('href', '') if anchor else ''
                        profile = urldefrag(urljoin(final_url, href))[0] if href else None
                        profile = profile if profile and _public(profile) else None
                        key = (source['college_id'], name)
                        entry = entries.setdefault(key, {'id': hashlib.sha256('|'.join(key).encode()).hexdigest()[:20],
                            'name': name, 'college_id': source['college_id'], 'unit': source['unit'],
                            'profile_urls': [], 'directories': []})
                        if raw_name != name:
                            entry.setdefault('raw_name', raw_name)
                        if title_hint:
                            entry.setdefault('title_hint', title_hint)
                            entry.setdefault('title_hint_evidence', {
                                'url': final_url, 'snippet': raw_name, 'artifact': artifact,
                            })
                        if profile and profile not in entry['profile_urls']:
                            entry['profile_urls'].append(profile)
                        directory = {'url': final_url, 'category_path': path, 'artifact': artifact}
                        if directory not in entry['directories']:
                            entry['directories'].append(directory)
                    follow = [(source.get('pagination_selector'), False), (source.get('category_selector'), True)]
                    if not nodes:
                        follow.append((source.get('empty_follow_selector'), False))
                    for selector, category in follow:
                        if not selector:
                            continue
                        for link in soup.select(selector):
                            href = link.get('href', '')
                            target = urldefrag(urljoin(final_url, href))[0]
                            if not href or not _public(target) or urlsplit(target).netloc != urlsplit(source['url']).netloc:
                                continue
                            next_path = source.get('category_prefix', []) + [link.get_text(' ', strip=True)] if category else path
                            if target not in visited:
                                pending.append((target, next_path))
                except Exception as error:
                    failures.append({'url': url, 'status': getattr(error, 'status', 'directory_parse_failed'),
                                     'error_type': type(error).__name__})
            if pending:
                failures.append({'url': source['url'], 'status': 'page_limit'})
        values = list(entries.values())
        coverage = {'college_id': sources[0]['college_id'], 'unit': sources[0]['unit'],
                    'directory_pages': len(pages), 'entries': len(values),
                    'with_profile': sum(bool(e['profile_urls']) for e in values),
                    'directory_only': sum(not e['profile_urls'] for e in values),
                    'complete': not failures, 'failures': failures,
                    'roots': [s['url'] for s in sources]}
        return values, coverage

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(college, groups.values()))
    result = {'collected_at': datetime.now(timezone.utc).isoformat(),
              'scope': manifest.get('scope', ''), 'entries': [e for entries, _ in results for e in entries],
              'coverage': [coverage for _, coverage in results]}
    (output / 'entrances.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    lines = ['# 八院系导师入口采集', '', '| 院系 | 目录页 | 条目 | 有个人页 | 仅目录 | 目录遍历完成 |', '| --- | ---: | ---: | ---: | ---: | --- |']
    for coverage in result['coverage']:
        lines.append('| {unit} | {directory_pages} | {entries} | {with_profile} | {directory_only} | {complete} |'.format(**coverage))
        if coverage['failures']:
            lines.append('\n```json\n' + json.dumps(coverage['failures'], ensure_ascii=False, indent=2) + '\n```\n')
    lines.append('\n统计口径：按院系目录中的姓名聚合展示，保留所有不同个人页地址；不按同名跨院系合并。目录完成仅指配置的在职师资栏目及其分页遍历完成，不代表逐一验证个人页当前可访问。')
    (output / 'report.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sources', required=True)
    parser.add_argument('--output', default='collection_output/entrances')
    parser.add_argument('--frontend-output')
    args = parser.parse_args()
    result = discover(json.loads(Path(args.sources).read_text(encoding='utf-8')), args.output)
    if args.frontend_output:
        path = Path(args.frontend_output)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    for coverage in result['coverage']:
        print('{unit}: {entries} entries, {with_profile} profile links, {directory_pages} directory pages, complete={complete}'.format(**coverage))
    return 0 if all(c['complete'] for c in result['coverage']) else 1


if __name__ == '__main__':
    raise SystemExit(main())
