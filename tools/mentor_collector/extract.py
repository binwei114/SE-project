"""Conservative extraction: quotes are candidates, never verified facts."""
import re
import copy
from datetime import date


def page_text(soup):
    content = copy.deepcopy(soup)
    for node in content.select('script,style,nav,header,footer'):
        node.decompose()
    for block in content.select('p,div,li,br,h1,h2,h3,h4,section'):
        block.insert_before('\n')
        block.append('\n')
    return content.get_text('', strip=False)


def admissions(text, url, evidence):
    results = []
    # Keep deadline and hosting-unit context within the same paragraph.
    for paragraph in text.splitlines():
        for sentence in re.split(r'(?<=[。！？])', paragraph):
            if not re.search(r'招收|招生|招募|recruit|accepting|applications? for', sentence, re.I):
                continue
            if re.search(r'不招|暂停招|停止招|不再招|not accepting', sentence, re.I):
                continue
            levels = []
            if re.search(r'硕士|master', sentence, re.I):
                levels.append('masters')
            if re.search(r'博士(?!后)|Ph\.?D', sentence, re.I):
                levels.append('doctoral')
            if not levels:
                continue
            year = re.search(r'(20\d{2})\s*年?\s*(?:度|级)?\s*(?:硕士|博士|研究生|招生|招收)|(?:招收|招生)\s*(20\d{2})', sentence)
            year = int(next(g for g in year.groups() if g)) if year else None
            historical = bool(re.search(r'已截止|已结束|往年|历史公告|closed', paragraph, re.I))
            status = 'historical' if historical else 'year_specific' if year else 'long_term' if re.search(r'长期|常年|每年|每学年|ongoing|every year', sentence, re.I) else 'needs_review'
            unit = re.search(r'(?:招生依托单位|依托|通过)\s*[：:]?\s*([^，。；\n]+)', paragraph)
            deadline = re.search(r'(?:截止日期|截止时间|报名截止)\s*[：:]?\s*([^，。；\n]+)', paragraph)
            if deadline:
                parts = re.search(r'(20\d{2})[年/-](\d{1,2})[月/-](\d{1,2})', deadline.group(1))
                if parts:
                    try:
                        cutoff = date(*map(int, parts.groups()))
                        collected = date.fromisoformat(evidence['collected_at'][:10])
                        if cutoff < collected:
                            status = 'historical'
                    except ValueError:
                        status = 'needs_review'
            results.append(dict(evidence, quote=paragraph, url=url, levels=levels, year=year,
                                status=status, hosting_unit=unit.group(1).strip() if unit else None,
                                deadline=deadline.group(1).strip() if deadline else None,
                                current_quota_verified=False))
    return results


def admission_status(items):
    if not items:
        return 'not_found'
    for state in ('needs_review', 'year_specific', 'long_term', 'historical'):
        if any(a['status'] == state for a in items):
            return state


FIELD_LABELS = {
    'title': r'职称|Title|Position', 'major': r'专业|Major',
    'institute': r'研究所|所属研究所|Institute',
    'research_directions': r'研究方向|研究领域|Research Interests?|Research Areas?',
    'description': r'个人简介|简介|Biography|About me',
    'topics': r'研究课题|课题|Research Topics?',
}
RELATED = re.compile(r'计算机|人工智能|机器学习|数据|软件|网络|电子|电路|芯片|信息|智能|视觉|图形|语言处理|信号|通信|半导体|computer|machine learning|artificial intelligence|data|electronic|circuit|software|robot|signal', re.I)


def profile_fields(soup, evidence, selectors=None):
    for node in soup.select('script,style,nav,header,footer'):
        node.decompose()
    text = page_text(soup)
    fields, proofs = {}, {}
    for field, labels in FIELD_LABELS.items():
        selector = (selectors or {}).get(field)
        nodes = soup.select(selector) if selector else []
        matches = [n.get_text(' ', strip=True) for n in nodes] if nodes else [
            m.group(1).strip() for m in re.finditer(r'(?:^|\n)(?:' + labels + r')\s*[：:]\s*([^\n]+)', text, re.I)]
        fields[field] = matches if field in ('topics', 'research_directions') else matches[0] if matches else None
        if matches:
            proofs[field] = [dict(evidence, snippet=m) for m in matches]
    match = re.search(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}', text)
    if match:
        fields['email'] = match.group()
        proofs['email'] = [dict(evidence, snippet=match.group())]
    basis = '\n'.join(fields['research_directions'] + fields['topics'] + [fields['description'] or ''])
    fields['relevance'] = {'status': 'supported' if RELATED.search(basis) else 'needs_review',
                           'quote': basis, 'source_url': evidence['url']}
    return fields, proofs


def papers(soup, evidence, selector=None):
    result = []
    for entry in soup.select(selector or 'li'):
        link = entry.find('a', href=True)
        if not link:
            continue
        from urllib.parse import urljoin
        title = link.get_text(' ', strip=True)
        if not title:
            continue
        year = re.search(r'\b(19\d{2}|20\d{2})\b', entry.get_text(' ', strip=True))
        result.append({'title': title, 'year': int(year.group()) if year else None,
                       'url': urljoin(evidence['url'], link['href']), 'source_url': evidence['url'],
                       'evidence': dict(evidence, snippet=entry.get_text(' ', strip=True))})
    return result
