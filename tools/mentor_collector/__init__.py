"""Local, evidence-preserving mentor collection. No production imports."""
import copy
import hashlib
import json
import re
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urldefrag, urlsplit

import soupsieve

from bs4 import BeautifulSoup

from .report import write_report
from .summarize import enrich
from .documents import pdf_content
from .images import restore_images
from .extract import admissions, admission_status, profile_fields, papers, page_text


def _now():
    return datetime.now(timezone.utc).isoformat()


def _write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def _url(url):
    return urldefrag(url)[0]


def _stable(value):
    if isinstance(value, dict):
        return {k: _stable(v) for k, v in value.items() if k not in ('collected_at', 'batch_id')}
    if isinstance(value, list):
        return [_stable(v) for v in value]
    return value


def _merge(person, extra):
    for key in ('affiliations', 'directories', 'identity_urls', 'admissions', 'papers'):
        for item in extra.get(key, []):
            if _stable(item) not in [_stable(v) for v in person.setdefault(key, [])]:
                person[key].append(item)
    for key in ('title', 'major', 'institute', 'description', 'email', 'research_directions', 'topics'):
        value = extra.get(key)
        if not value:
            continue
        if not person.get(key):
            person[key] = value
        elif person[key] != value:
            conflict = {'field': key, 'kept': person[key], 'alternative': value,
                        'source_url': extra.get('homepage_url'), 'status': 'needs_review'}
            if conflict not in person.setdefault('conflicts', []):
                person['conflicts'].append(conflict)
    for key, proofs in extra.get('evidence', {}).items():
        existing = person.setdefault('evidence', {}).setdefault(key, [])
        for proof in proofs:
            if _stable(proof) not in [_stable(v) for v in existing]:
                existing.append(proof)
    person['admission_status'] = admission_status(person['admissions'])


def collect(manifest, output, *, collector, fetcher, limit=20, previous=None, model=None, refresh='all', summarize=False):
    if not isinstance(manifest, dict) or not isinstance(manifest.get('sources'), list) or not manifest['sources']:
        raise ValueError('sources must be a nonempty array')
    if summarize and model is None:
        raise ValueError('summarization requires a configured model')
    if limit < 1 or refresh not in ('all', 'profile', 'admissions'):
        raise ValueError('invalid limit or refresh category')
    if not 1 <= manifest.get('max_pdf_pages', 3) <= 20:
        raise ValueError('max_pdf_pages must be 1..20')
    for source in manifest['sources']:
        if source.get('type') not in ('directory', 'profile') or not source.get('unit') or not isinstance(source.get('category_path'), list):
            raise ValueError('each source needs type, unit and category_path')
        parts = urlsplit(source['url'])
        if parts.scheme not in ('https', 'http') or not parts.hostname or parts.username or parts.password:
            raise ValueError('source must be a public HTTP(S) URL without credentials')
        if source['type'] == 'directory' and not source.get('teacher_selector'):
            raise ValueError('directory source needs teacher_selector')
        if not 1 <= source.get('max_pages', 20) <= 100:
            raise ValueError('max_pages must be 1..100')
        for key, value in source.items():
            if key.endswith('_selector'):
                soupsieve.compile(value)
        for value in source.get('field_selectors', {}).values():
            soupsieve.compile(value)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    (output / 'evidence').mkdir(exist_ok=True)
    old = json.loads(Path(previous).read_text(encoding='utf-8')) if previous else {'people': [], 'sources': {}}
    if model:
        for key, value in old.get('summary_cache', {}).items():
            if isinstance(value, dict) and isinstance(value.get('claims'), list) and isinstance(value.get('papers'), list):
                model.summary_cache[key] = value
        for key, value in old.get('recognition_cache', {}).items():
            if isinstance(value, dict) and isinstance(value.get('text'), str) and type(value.get('uncertain')) is bool:
                model.cache[key] = value
    if previous and Path(previous).parent.resolve() != output.resolve():
        evidence_dir = Path(previous).parent / 'evidence'
        if evidence_dir.exists():
            for artifact in evidence_dir.iterdir():
                if artifact.is_file():
                    shutil.copy2(str(artifact), str(output / 'evidence' / artifact.name))
    batch = {'id': uuid.uuid4().hex, 'collected_at': _now(), 'collector': collector,
             'limit': limit, 'refresh': refresh, 'scope': manifest, 'review': {
                 'status': 'pending', 'reviewer': None, 'date': None, 'conclusion': None}}
    people, identities, cache, sources, failures = [], {}, {}, {}, []
    complete_directories, seen_profiles = set(), set()

    def read(url):
        url = _url(url)
        if url in cache:
            return cache[url]
        try:
            response = fetcher(url)
            is_pdf = 'application/pdf' in response.get('content_type', '') or response['body'].startswith(b'%PDF-')
            artifact = 'evidence/' + hashlib.sha256(response['body']).hexdigest() + ('.pdf' if is_pdf else '.html')
            (output / artifact).write_bytes(response['body'])
            evidence = {'url': response['url'], 'artifact': artifact, 'collected_at': batch['collected_at']}
            sources[url] = dict(evidence, status='ok', sha256=hashlib.sha256(response['body']).hexdigest())
            if is_pdf:
                soup, evidence = pdf_content(response['body'], evidence, output=output, model=model,
                                             failures=failures, max_pages=manifest.get('max_pdf_pages', 3))
            else:
                soup = BeautifulSoup(response['body'], 'html.parser')
            cache[url] = (soup, evidence)
        except Exception as error:
            # Do not echo exception text: transport errors can include credentials.
            failures.append({'url': url, 'status': getattr(error, 'status', 'fetch_failed'),
                             'error_type': type(error).__name__, 'action': 'manual_review'})
            sources[url] = dict(old.get('sources', {}).get(url, {}), url=url, status='unavailable', collected_at=batch['collected_at'])
            cache[url] = None
        return cache[url]

    for source in manifest['sources']:
        directory_failed = False
        pending, visited = [source['url']], set()
        while pending and len(visited) < source.get('max_pages', 20):
            directory_url = _url(pending.pop(0))
            if directory_url in visited:
                continue
            visited.add(directory_url)
            page = read(directory_url)
            if page is None:
                directory_failed = True
                continue
            soup, directory_evidence = page
            if source.get('pagination_selector'):
                pending.extend(urljoin(directory_evidence['url'], a['href']) for a in soup.select(source['pagination_selector']) if a.get('href'))
            if source.get('type') == 'profile':
                link = BeautifulSoup('<a></a>', 'html.parser').a
                link['href'] = source['url']
                link.string = source.get('name', '')
                links = [link]
            else:
                links = soup.select(source['teacher_selector'])
                if not links:
                    directory_failed = True
                    failures.append({'url': directory_url, 'status': 'teacher_selector_empty', 'action': 'manual_review'})
            for link in links:
                if not link.get('href'):
                    continue
                url = _url(urljoin(directory_evidence['url'], link['href']))
                seen_profiles.add(url)
                if url in identities:
                    existing = identities[url]
                    _merge(existing, {'directories': [source], 'affiliations': [source['unit']],
                                      'evidence': {'affiliations': [dict(directory_evidence, snippet=source['unit'])]}})
                    continue
                if len(people) >= limit:
                    continue
                profile = read(url)
                if profile is None:
                    continue
                profile_soup, evidence = profile
                profile_soup = copy.deepcopy(profile_soup)
                name_node = profile_soup.select_one(source['name_selector']) if source.get('name_selector') else profile_soup.h1
                name = name_node.get_text(strip=True) if name_node else link.get_text(strip=True)
                if source.get('content_selector'):
                    content = profile_soup.select_one(source['content_selector'])
                    if content is None:
                        failures.append({'url': url, 'status': 'content_selector_empty', 'action': 'manual_review'})
                        continue
                    profile_soup = content
                for boilerplate in profile_soup.select('script,style,nav,header,footer'):
                    boilerplate.decompose()
                evidence = restore_images(profile_soup, evidence, fetcher=fetcher,
                    output=output, model=model, failures=failures, selector=source.get('image_selector'), transcriptions=source.get('image_transcriptions'))
                text = page_text(profile_soup)
                person = {'id': hashlib.sha256(url.encode()).hexdigest()[:20], 'name': name,
                          'homepage_url': url, 'identity_urls': [url, evidence['url']], 'conflicts': [], 'affiliations': [source['unit']],
                          'email': None, 'directories': [source],
                          'evidence': {'name': [dict(evidence if name_node else directory_evidence, snippet=name)],
                                       'affiliations': [dict(directory_evidence, snippet=source['unit'])]}}
                fields, proofs = profile_fields(profile_soup, evidence, source.get('field_selectors'),
                                                department_as_major=False)
                person.update(fields)
                person['email_status'] = 'needs_review' if evidence['recognition'] else 'unverified' if person['email'] else 'not_provided'
                person['evidence'].update(proofs)
                if evidence['recognition']:
                    person['evidence']['recognition'] = [evidence]
                person['papers'] = []
                person['paper_scope'] = 'homepage_and_direct_publications_only'
                person['admissions'] = admissions(text, evidence['url'], evidence)
                if source.get('paper_selector'):
                    person['papers'].extend(papers(profile_soup, evidence, source['paper_selector']))
                profile_pages = [(profile_soup, evidence)]
                home_links = profile_soup.select(source['homepage_selector']) if source.get('homepage_selector') else [
                    a for a in profile_soup.find_all('a', href=True) if re.search(r'个人主页|个人网站|personal (?:home|web)|^homepage$', a.get_text(' ', strip=True), re.I)]
                for home_link in home_links[:1]:
                    home_url = _url(urljoin(evidence['url'], home_link['href']))
                    if home_url in person['identity_urls']:
                        continue
                    person['identity_urls'].append(home_url)
                    home_page = read(home_url)
                    if home_page:
                        home_soup, home_evidence = home_page
                        home_soup = copy.deepcopy(home_soup)
                        for node in home_soup.select('script,style,nav,header,footer'):
                            node.decompose()
                        home_evidence = restore_images(home_soup, home_evidence, fetcher=fetcher, output=output, model=model, failures=failures, selector=source.get('image_selector'), transcriptions=source.get('image_transcriptions'))
                        profile_pages.append((home_soup, home_evidence))
                        home_fields, home_proofs = profile_fields(home_soup, home_evidence, source.get('field_selectors'),
                                                        department_as_major=False)
                        _merge(person, dict(home_fields, evidence=home_proofs, homepage_url=home_url))
                        person['admissions'].extend(admissions(page_text(home_soup), home_url, home_evidence))
                        person['papers'].extend(papers(home_soup, home_evidence, source.get('paper_selector', '.publications li, #publications li, .papers li, #papers li')))
                summary_pages = list(profile_pages)
                # Explicitly selected person-specific sources; not automatic web traversal or identity evidence.
                person['supplementary_sources'] = []
                for supplement in source.get('supplementary_sources', [])[:3]:
                    supplementary = read(supplement['url'])
                    if supplementary is None:
                        continue
                    extra_soup, extra_proof = supplementary
                    extra_soup = copy.deepcopy(extra_soup)
                    if supplement.get('content_selector'):
                        extra_soup = extra_soup.select_one(supplement['content_selector'])
                        if extra_soup is None:
                            failures.append({'url': supplement['url'], 'status': 'content_selector_empty', 'action': 'manual_review'})
                            continue
                    for node in extra_soup.select('script,style,nav,header,footer'):
                        node.decompose()
                    extra_proof = dict(extra_proof, discovery={'method': 'maintainer_selected_source',
                                       'person_url': url, 'reason': supplement.get('reason', '')})
                    if supplement.get('kind') in ('publication', 'publication_index'):
                        person['paper_scope'] = 'homepage_and_selected_publication_sources'
                    summary_pages.append((extra_soup, extra_proof))
                    person['supplementary_sources'].append(extra_proof['url'])
                related_links = [(a, proof) for page_soup, proof in profile_pages for a in page_soup.find_all('a', href=True)]
                related_seen = set()
                for related_link, parent_evidence in related_links:
                    label = related_link.get_text(' ', strip=True)
                    kind = 'publications' if re.search(r'publications|论文|发表成果|代表作', label, re.I) else 'admissions' if re.search(r'招生|recruit|prospective students', label, re.I) else None
                    if kind is None or (refresh == 'profile' and kind == 'admissions') or (refresh == 'admissions' and kind == 'publications'):
                        continue
                    related_url = _url(urljoin(parent_evidence['url'], related_link['href']))
                    if related_url in related_seen:
                        continue
                    if len(related_seen) >= 8:
                        failures.append({'url': parent_evidence['url'], 'status': 'related_link_limit', 'action': 'manual_review'})
                        break
                    related_seen.add(related_url)
                    related = read(related_url)
                    if related is None:
                        continue
                    related_soup, related_evidence = related
                    if kind == 'publications':
                        summary_pages.append((related_soup, related_evidence))
                        person['papers'].extend(papers(related_soup, related_evidence, source.get('paper_selector')))
                    else:
                        related_soup = copy.deepcopy(related_soup)
                        related_evidence = restore_images(related_soup, related_evidence, fetcher=fetcher, output=output, model=model, failures=failures, selector=source.get('image_selector'), transcriptions=source.get('image_transcriptions'))
                        person['admissions'].extend(admissions(page_text(related_soup), related_evidence['url'], related_evidence))
                if summarize and model and refresh != 'admissions':
                    try:
                        enrich(person, summary_pages, model)
                    except ValueError:
                        person['summary_status'] = 'failed'
                        failures.append({'url': url, 'status': 'summary_failed', 'action': 'manual_review'})
                person['admission_status'] = admission_status(person['admissions'])
                matches = [p for p in people if p['name'] == person['name'] and set(p['identity_urls']) & set(person['identity_urls'])]
                if matches:
                    existing = matches[0]
                    _merge(existing, person)
                    for identity_url in existing['identity_urls']:
                        identities[identity_url] = existing
                else:
                    prior = next((p for p in old['people'] if set(p.get('identity_urls', [p['homepage_url']])) & set(person['identity_urls'])), None)
                    if prior:
                        person['id'] = prior['id']
                    people.append(person)
                    for identity_url in person['identity_urls']:
                        identities[identity_url] = person
        if pending:
            failures.append({'url': source['url'], 'status': 'pagination_limit', 'action': 'manual_review'})
        if not directory_failed and not pending and source['type'] == 'directory':
            complete_directories.add(source['url'])
    changes = []
    old_people = {p['id']: p for p in old['people']}
    for person in people:
        prior = old_people.get(person['id'])
        if prior:
            if refresh == 'admissions':
                for key, value in prior.items():
                    if key not in ('admissions', 'admission_status'):
                        person[key] = copy.deepcopy(value)
            elif refresh == 'profile':
                person['admissions'] = copy.deepcopy(prior['admissions'])
            failed_urls = {failure['url'] for failure in failures}
            for field in ('title', 'major', 'institute', 'description', 'email', 'research_directions', 'topics'):
                proofs = prior.get('evidence', {}).get(field, [])
                if not person.get(field) and any(p['url'] in failed_urls or any(n.get('image_url') in failed_urls for n in p.get('recognition', [])) for p in proofs):
                    person[field] = copy.deepcopy(prior.get(field))
                    person['evidence'][field] = copy.deepcopy(proofs)
                    if field == 'email':
                        person['email_status'] = 'needs_review'
                    if field == 'description' and prior.get('description_kind'):
                        person['description_kind'] = prior['description_kind']
            for paper in prior.get('papers', []):
                if paper['source_url'] in failed_urls and _stable(paper) not in [_stable(p) for p in person['papers']]:
                    person['papers'].append(copy.deepcopy(paper))
            for item in prior.get('admissions', []):
                if item['url'] in failed_urls and _stable(item) not in [_stable(a) for a in person['admissions']]:
                    person['admissions'].append(copy.deepcopy(item))
            person['admission_status'] = admission_status(person['admissions'])
        if not prior:
            changes.append({'kind': 'added', 'person_id': person['id']})
        elif _stable(prior) != _stable(person):
            changes.append({'kind': 'modified', 'person_id': person['id'],
                            'before': prior, 'after': copy.deepcopy(person)})
    for url, source in sources.items():
        prior = old.get('sources', {}).get(url)
        if source['status'] != 'ok':
            changes.append({'kind': 'source_unavailable', 'url': url})
        elif prior and prior.get('sha256') != source['sha256']:
            changes.append({'kind': 'source_changed', 'url': url,
                            'before': prior, 'after': source})
            for person in people:
                if person['homepage_url'] == url and not any(c.get('person_id') == person['id'] for c in changes):
                    changes.append({'kind': 'modified', 'person_id': person['id'], 'reason': 'source_content_changed'})
    for prior in old['people']:
        if prior['id'] not in {p['id'] for p in people}:
            people.append(prior)
            roots = {entry['url'] for entry in prior.get('directories', [])}
            absent = not set(prior.get('identity_urls', [prior['homepage_url']])) & seen_profiles
            possible_removal = bool(roots and roots <= complete_directories and absent)
            changes.append({'kind': 'possibly_removed' if possible_removal else 'retained_unchecked',
                            'person_id': prior['id'], 'reason': 'requires_manual_review'})
    result = {'schema_version': 1, 'batch': batch, 'people': people,
              'model_usage': model.usage if model else [],
              'recognition_cache': model.cache if model else old.get('recognition_cache', {}),
              'summary_cache': model.summary_cache if model else old.get('summary_cache', {}),
              'sources': dict(old.get('sources', {}), **sources), 'changes': changes, 'failures': failures}
    _write(output / 'candidates.json', result)
    _write(output / 'changes.json', changes)
    write_report(result, output)
    return result
