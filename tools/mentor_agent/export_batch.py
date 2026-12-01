"""Export evidenced enrichment records as a controlled import manifest."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import re

from tools.mentor_collector.extract import direction_items, objective_description
from tools.mentor_collector.names import TITLE_PATTERN

from . import discover, merge, pages, result, search
from .directions_map import STANDARD_DIRECTIONS, map_to_standard_directions
from .refine import _clean_cached_fields, _verified, split_cached_urls


LEADING_BULLET = re.compile(r'^\s*(?:\[\d{1,3}\]|[（(]\d{1,3}[)）]|\d{1,3}[、.．)]\s*|[-·•]\s*)')


def _smart_truncate(text, limit):
    text = (text or '').replace('\x00', '').strip()
    if not limit or len(text) <= limit:
        return text
    cut = text[:limit - 1]
    boundary = max(cut.rfind('。'), cut.rfind('. '), cut.rfind('；'), cut.rfind('; '), cut.rfind('，'), cut.rfind(', '), cut.rfind(' '))
    if boundary >= int(limit * 0.65):
        cut = cut[:boundary].rstrip(' ,，;；.。')
    return cut + '…'


def _clean(value, limit=None):
    text = (value or '').replace('\x00', '').strip()
    return _smart_truncate(text, limit) if limit else text


def _unique(values, limit=None):
    seen = set()
    out = []
    for value in values:
        value = _clean(value, limit)
        key = ' '.join(value.casefold().split())
        if key and key not in seen:
            seen.add(key)
            out.append(value)
    return out


def _evidenced(person, field, key='value'):
    data = person.get(field) or {}
    if any(search.normalize(proof.get('url') or '') for proof in data.get('evidence') or []):
        return data.get(key)


def _first(group, field):
    return next((value for person in group if (value := _clean(_evidenced(person, field)))), '')


def _values(group, *fields):
    return _unique(value for person in group for field in fields
                   for value in (_evidenced(person, field, 'values') or []))


def _clean_unit_name(unit):
    text = _clean(unit, 60)
    if text.startswith('北京大学') and len(text) > 6 and '医院' not in text:
        text = text[len('北京大学'):].strip()
    return text


def _clean_title(title):
    text = _clean(title, 50)
    if len(text) > 20:
        parts = re.findall(rf'(?:教授级)?(?:{TITLE_PATTERN})(?:[，、/\s]*(?:博士生导师|博导|硕导))?', text)
        if parts:
            return _clean('、'.join(_unique(parts)), 50)
    return text


def _affiliations(group):
    employers = [p for p in group if p.get('unit_role') != 'admissions_host']
    employer_units = []
    for p in employers:
        base_unit = _clean_unit_name(p['unit'])
        ext = _evidenced(p, 'employer_unit') if p.get('college_id') == 'interdisciplinary' else None
        if base_unit:
            employer_units.append(base_unit)
        if ext:
            for part in re.split(r'[&/、，,]+', ext):
                cleaned = _clean_unit_name(part)
                if cleaned:
                    employer_units.append(cleaned)
    employer_units = _unique(employer_units)
    hosts = _unique(_clean_unit_name(p['unit']) for p in group if p.get('unit_role') == 'admissions_host')
    if not employer_units:
        suffix = '（招生依托）'
        if not hosts:
            return '', '', []
        college = _clean(hosts[0], 100 - len(suffix))
        for host in hosts[1:]:
            if len(college) + len(host) + len(suffix) + 3 <= 100:
                college += ' / ' + host
        return college + suffix, hosts[0], [host + '招生依托' for host in hosts]
    primary, *secondary = employer_units
    others = secondary + [host + '招生依托' for host in hosts if host not in employer_units]
    college = _clean(primary, 100)
    selected = []
    for other in others:
        trial = '（兼' + ' / '.join(selected + [other]) + '）'
        if len(college) + len(trial) <= 100:
            selected.append(other)
    if selected:
        college += '（兼' + ' / '.join(selected) + '）'
    return college, primary, others


def _papers(group, source):
    out, seen = [], set()
    for field in ('papers_from_homepage', 'papers_from_index'):
        for person in group:
            for entry in person.get(field) or []:
                raw_title = entry.get('title') or ''
                snippet = ((entry.get('evidence') or {}).get('snippet') or '').strip()
                if snippet and len(snippet) > len(raw_title) and snippet.startswith(raw_title[:40]):
                    raw_title = snippet
                title = _clean(LEADING_BULLET.sub('', raw_title), 500)
                key = ' '.join(title.casefold().split())
                if not key or key in seen:
                    continue
                seen.add(key)
                url = search.normalize(entry.get('url') or '') or search.normalize(entry.get('source_url') or '')
                out.append({'title': title, 'url': url or source})
                if len(out) == 10:
                    return out
    return out


def _clean_topic_list(values, limit=200, max_items=10):
    cleaned = []
    for raw in values:
        item = _clean(LEADING_BULLET.sub('', raw or ''), limit)
        if not item or re.match(r'^[,，.。;；:\d\s-]+$', item):
            continue
        cleaned.append(item)
    return _unique(cleaned, limit)[:max_items]


def _description(group, source):
    biographies = _unique(objective_description(_evidenced(person, 'description') or '')
                          for person in group)
    services = _clean_topic_list(_values(group, 'academic_services'), limit=220, max_items=8)
    courses = _clean_topic_list(_values(group, 'courses'), limit=100, max_items=8)
    details = []
    for key, label in (('email', '电子邮箱'), ('office', '办公地点'), ('phone', '办公电话')):
        value = _clean(_first(group, key), 320)
        if value:
            details.append(label + '：' + value)
    details.append('来源核验：' + ('北大官方条目' if pages.classify_url(source) == 'official_entry'
                                  else '已核验的北大个人主页'))
    tail_blocks = []
    if services:
        tail_blocks.append('【学术任职】\n' + '\n'.join(services))
    if courses:
        tail_blocks.append('【讲授课程】\n' + '、'.join(courses))
    tail_blocks.append('【公开信息】' + '；'.join(details))
    metadata = '\n\n' + '\n\n'.join(tail_blocks)
    if len(metadata) > 1200:
        metadata = '\n\n【公开信息】' + '；'.join(details)
    bio = _smart_truncate('\n'.join(biographies), max(100, 2000 - len(metadata)))
    return (bio + metadata).strip()


def _provenance(group):
    return [{
        'sample_id': person['sample_id'],
        'raw_sample_id': person.get('raw_sample_id'),
        'entrance_id': person.get('entrance_id'),
        'unit': person['unit'],
        'unit_role': person.get('unit_role', 'employer'),
        'entry_url': person.get('entry_url'),
        'entry_basis': person.get('entry_basis'),
        'homepage': person.get('homepage'),
        'gate': person.get('gate'),
        'directories': person.get('directories') or [],
        'evidence': {key: value['evidence'] for key, value in person.items()
                     if isinstance(value, dict) and value.get('evidence') and key != 'homepage'},
    } for person in group]


def _export_group(records):
    records = sorted(records, key=lambda item: item[1].get('unit_role') == 'admissions_host')
    primary_key, primary = records[0]
    group = [person for _, person in records]
    sample_ids = sorted(p['sample_id'] for p in group)
    base = dict(person_key=primary_key, sample_ids=sample_ids,
                name=_clean(primary['name'], 100))
    entries = [search.normalize(p.get('entry_url') or '') for p in group]
    homepages = [p['homepage'] for p in group if discover.homepage_url(p['homepage'].get('url') or '')]
    source = next((url for url in entries if url and pages.classify_url(url) == 'official_entry'), None)
    if not source:
        source = next((search.normalize(home['url']) for home in homepages
                       if pages.is_pku(home['url']) and _verified(home)), None)

    def exclude(reason, detail):
        return None, dict(base, unit=primary['unit'], reason=reason, detail=detail, source_url=source)

    if all((p.get('gate') or {}).get('status') == 'reject' or p.get('status') == 'skipped' for p in group):
        return exclude('gate_rejected', '组内目录记录均未通过相关性闸门')
    title = _first(group, 'title')
    if not title:
        return exclude('missing_title', '缺少有来源证据的学术职称')
    if not source:
        return exclude('missing_source_url', '缺少北大官方条目或已核验的北大个人主页')

    college, primary_unit, unit_tags = _affiliations(group)
    if not base['name'] or not college:
        return exclude('missing_identity', '缺少姓名或院系')
    major = _first(group, 'major')
    raw = _values(group, 'research_directions', 'raw_directions')
    topics = _values(group, 'topics')
    descriptions = _unique(_evidenced(p, 'description') for p in group)
    mapped = map_to_standard_directions(raw, topics, '\n'.join(descriptions), primary_unit, major)
    verified = [value for value in _values(group, 'standard_directions') if value in STANDARD_DIRECTIONS]
    directions = _unique(mapped + verified)
    if not directions:
        return exclude('unmapped_direction', '缺少可归入标准目录的研究方向')

    concise = _unique((term for value in raw for term in direction_items(value)[0]), 50)
    unit_tags = _unique(unit_tags, 50)[:12]
    tags = _unique(concise[:12 - len(unit_tags)] + unit_tags)
    item = dict(base, title=_clean_title(title), college=college, major=_clean(major, 100),
                research_directions=directions, topics=_clean_topic_list(topics, 200, 10),
                description=_description(group, source), source_url=source,
                homepage_url=search.normalize(homepages[0]['url']) if homepages else None,
                papers=_papers(group, source), tags=tags,
                provenance=_provenance(group))
    return item, None


def export_batch(batch_dir, batch_id, output_path, entrances_path=None) -> dict:
    people, index = result.load_batch(batch_dir, entrances_path)
    for person in people:
        split_cached_urls(person)
        _clean_cached_fields(person)
    keys = result.record_keys(people)
    by_id = dict(zip(keys, people))
    merged = merge.merge(people)
    groups = list(merged['duplicate_groups'])
    grouped = {sample_id for group in groups for sample_id in group}
    groups.extend([sample_id] for sample_id in by_id if sample_id not in grouped)
    items, excluded = [], []
    for group in sorted(groups):
        item, exclusion = _export_group([(key, by_id[key]) for key in group])
        if item:
            items.append(item)
        else:
            excluded.append(exclusion)
    manifest = {
        'schema_version': 1,
        'batch_id': batch_id,
        'generated_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'scope': index.get('scope') or '',
        'summary': {
            'source_records': len(people),
            'natural_people': merged['natural_count'],
            'ready_count': len(items),
            'excluded_count': len(excluded),
            'excluded_reasons': dict(Counter(row['reason'] for row in excluded)),
            'by_college': dict(Counter(row['college'] for row in items)),
            'by_direction': dict(Counter(direction for row in items for direction in row['research_directions'])),
        },
        'items': items,
        'excluded': excluded,
    }
    result.save(manifest, output_path)
    return manifest
