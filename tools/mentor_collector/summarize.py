"""Ground model-organized fields in the pages supplied by the collector."""
import re
from urllib.parse import urljoin, urlsplit

from .extract import page_text


def _normalized(text):
    return re.sub(r'\s+', '', text)


def enrich(person, pages, model):
    documents = []
    proofs = {}
    for soup, proof in pages:
        if proof['url'] in proofs:
            continue
        text = page_text(soup)[:14000]
        paragraphs = [{'id': 'd%sp%s' % (len(documents), i), 'text': line.strip()}
                      for i, line in enumerate(text.splitlines()) if line.strip()]
        documents.append({'url': proof['url'], 'text': text, 'paragraphs': paragraphs,
                          'links': [{'text': a.get_text(' ', strip=True), 'url': urljoin(proof['url'], a['href'])}
                                    for a in soup.find_all('a', href=True)]})
        proofs[proof['url']] = proof
    result = model.summarize_profile(person['name'], documents)
    by_url = {d['url']: d for d in documents}
    rejections = []
    accepted = 0
    supported_directions, direction_proofs = [], []

    def evidence_for(item):
        if not isinstance(item, dict):
            return None
        url, quote = item.get('source_url'), item.get('quote')
        if isinstance(url, str) and url in by_url and 'evidence_ids' in item:
            ids = item['evidence_ids']
            paragraphs = {p['id']: p['text'] for p in by_url[url]['paragraphs']}
            if not isinstance(ids, list) or not ids or any(not isinstance(i, str) or i not in paragraphs for i in ids):
                return None
            snippets = [paragraphs[i] for i in dict.fromkeys(ids)]
            return dict(proofs[url], snippet='\n[…]\n'.join(snippets), snippets=snippets, evidence_ids=ids,
                        method='model_summary', model=model.model, review_status='pending')
        if not isinstance(url, str) or url not in by_url or not isinstance(quote, str) or not quote.strip():
            return None
        if _normalized(quote) not in _normalized(by_url[url]['text']):
            return None
        return dict(proofs[url], snippet=quote, method='model_summary', model=model.model, review_status='pending')

    for claim in result['claims']:
        proof = evidence_for(claim)
        field = claim.get('field') if isinstance(claim, dict) else None
        value = claim.get('value') if isinstance(claim, dict) else None
        if proof is None or field not in ('description', 'research_directions', 'topics', 'email', 'major') or not isinstance(value, str) or not value.strip():
            rejections.append({'kind': 'claim', 'field': field, 'reason': 'invalid_or_untraceable_evidence'})
            continue
        if field == 'email' and (not re.fullmatch(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}', value) or value not in proof['snippet']):
            rejections.append({'kind': 'claim', 'field': field, 'reason': 'email_not_verbatim'})
            continue
        if field == 'topics':
            proof['basis'] = claim.get('basis', 'explicit_source')
        if field == 'research_directions':
            if value not in supported_directions:
                supported_directions.append(value)
            if proof not in direction_proofs:
                direction_proofs.append(proof)
        if field in ('research_directions', 'topics'):
            if value not in person[field]:
                person[field].append(value)
        elif not person.get(field):
            person[field] = value
        elif field == 'description' and person.get('description_kind') == 'model_summary':
            if value not in person[field]:
                person[field] += '\n\n' + value
        elif person[field] != value:
            # Keep original objective fields; model summaries supplement missing values.
            continue
        person['evidence'].setdefault(field, []).append(proof)
        accepted += 1
        if field == 'description':
            person['description_kind'] = 'model_summary'
        elif field == 'email':
            person['email_status'] = 'needs_review'
    if not person.get('description') and supported_directions:
        person['description'] = '研究方向包括' + '、'.join(supported_directions) + '。'
        person['description_kind'] = 'model_summary'
        person['evidence']['description'] = direction_proofs
    for paper in result['papers']:
        proof = evidence_for(paper)
        title = paper.get('title') if isinstance(paper, dict) else None
        year = paper.get('year') if isinstance(paper, dict) else None
        url = paper.get('url') if isinstance(paper, dict) else None
        valid = proof is not None and isinstance(title, str) and bool(title.strip()) and _normalized(title) in _normalized(proof['snippet'])
        if valid and year is not None:
            valid = type(year) is int and 1900 <= year <= 2100 and str(year) in proof['snippet']
        if valid and url is not None:
            valid = isinstance(url, str) and urlsplit(url).scheme in ('http', 'https') and url in {a['url'] for a in by_url[paper['source_url']]['links']}
        if not valid:
            rejections.append({'kind': 'paper', 'reason': 'invalid_or_untraceable_evidence'})
            continue
        if not any(p['title'] == title and p.get('url') == url for p in person['papers']):
            person['papers'].append({'title': title, 'year': year, 'url': url,
                                     'source_url': paper['source_url'], 'evidence': proof})
            accepted += 1
    person['summary_status'] = 'needs_review' if accepted else 'no_supported_additions'
    person['summary_rejections'] = rejections
