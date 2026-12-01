"""Conservative extraction: quotes are candidates, never verified facts."""
import re
import copy
from datetime import date

from bs4 import Comment


from .names import CJK_SPACES, TITLE_PATTERN


NOISE = 'nav, header, footer, script, style, .aside-menu, .letterList, .sub_left, .leftList'
BLOCKS = frozenset('p div li br h1 h2 h3 h4 h5 h6 section tr td th dt dd'.split())
HEADINGS = frozenset(('h1', 'h2', 'h3', 'h4', 'h5', 'h6'))


def clean_content(soup):
    content = copy.deepcopy(soup)
    for node in content.select(NOISE):
        node.decompose()
    return content


def _text(node, *, mark_headings=False):
    if node.name is None:
        return str(node) if isinstance(node, str) and not isinstance(node, Comment) else ''
    if node.name in BLOCKS:
        if mark_headings and node.name in HEADINGS:
            return '\n\x1e' + node.get_text(' ', strip=True) + '\n'
        return '\n' + ''.join(_text(child, mark_headings=mark_headings) for child in node.children) + '\n'
    return ''.join(_text(child, mark_headings=mark_headings) for child in node.children)


def page_text(soup):
    return _text(clean_content(soup))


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


INSTITUTE = r'所属研究所|研究所|Institute'
FIELD_LABELS = {
    'title': r'职称|Title|Position',
    'major': r'专业|Major',
    'department': r'所在部门|所在系|系所|教研室|中心|Department|Division',
    'institute': INSTITUTE,
    'employer_unit': r'所在院系|所属院系|人事关系所在单位',
    'research_directions': r'主要研究方向|研究方向|研究领域|研究兴趣|Research Interests?|Research Areas?',
    'description': r'个人简介|个人简历|简介|Biography|About Me',
    'topics': r'主要科研项目|主持科研项目|主要基金项目|科研项目|研究课题|课题|Research Projects?|Research Topics?',
    'academic_services': r'(?:主要)?学术(?:任职|兼职|服务)|社会兼职|程序委员会|组织委员会|(?:Academic|Professional)\s+Services?',
    'courses': r'讲授课程|主讲课程|开设课程|教学工作|Courses?(?:\s+Taught)?|Teaching',
}
SECTIONS = ('description', 'research_directions', 'topics', 'academic_services', 'courses')
OTHER_SECTIONS = (r'获奖(?:情况|记录)?|主要荣誉与获奖|荣誉(?:奖励|称号)?|教育(?:背景|经历)|科研/教育经历|工作经历|联系方式|'
                  r'办公电话|联系电话|办公地点|办公地址|电子邮箱|电子邮件|电话|邮箱|分工|课题组网站|课题组主页|实验室网站|'
                  r'研究成果(?:概况)?|'
                  r'招生(?:信息)?|学术(?:成果|论文)|论文|发表(?:论文)?|论著|代表作|代表性(?:学术论著|科研论文|论文|成果)|'
                  r'Honou?rs|Awards|Education|Experience|Contact|Publications?|Selected (?:Papers?|Publications?)')
SECTION_HEADING = re.compile(
    '|'.join(f'(?P<{field}>{FIELD_LABELS[field]})' for field in SECTIONS)
    + f'|(?P<other>{OTHER_SECTIONS})', re.I)
LABEL = re.compile(
    r'(?<![a-z])(?:' + '|'.join(f'(?P<{field}>{labels})' for field, labels in FIELD_LABELS.items())
    + r'|(?P<current>现任)|(?P<other>电子邮箱|电子邮件|邮箱|办公电话|办公地点|办公室|电话|'
      r'个人主页|主页|E-?mail|Phone|Tel|Office|Homepage))\s*[:：][ \t]*', re.I)
TITLE = re.compile(TITLE_PATTERN)
PRAISE = re.compile(r'著名|顶尖|享誉(?:国内外|国际|全球|世界|海内外)?|权威|杰出|大师|泰斗|'
                    r'深受学生(?:的)?(?:喜爱|欢迎|爱戴)?|广受好评|领军人物|\b(?:world[- ]renowned|renowned|prestigious)\b', re.I)
AWARDS = re.compile(r'^(?:\d{4}年\s*)?(?:(?:主要)?(?:获奖|荣誉)|曾获|先后获|荣获|获得.{0,20}(?:奖|称号))')
BIO_START = re.compile(r'^(?:\d{4}年\s*)?(?:现任|现为|目前担任|主要从事|研究工作|长期从事|毕业于|获.{0,20}学位|'
                       r'加入北京大学|由Springer|曾获|主持|承担|拥有|I am |I received |I joined |My research )', re.I)
DIRECTION_SENTENCE = re.compile(r'^(?:(?:目前|长期|主要)?(?:从事|致力于|提出|开展)|'
                                r'(?:my|our) research|I (?:study|research))', re.I)
NUMBER = re.compile(r'(?:^|(?<=[。；;\n]))\s*(?:[（(]\d{1,2}[）)]|\d{1,2}[、.．)])\s*')
RELATED = re.compile(r'计算机|人工智能|机器学习|数据|软件|网络|电子|电路|芯片|信息|智能|视觉|图形|语言处理|信号|通信|半导体|computer|machine learning|artificial intelligence|data|electronic|circuit|software|robot|signal', re.I)


def objective_description(value):
    lines = []
    for line in value.splitlines():
        line = re.sub(r'^\s*(?:[（(]?\d{1,2}[.、）)]\s*|[-•]\s+)', '', line).strip()
        if AWARDS.match(line):
            continue
        line = PRAISE.sub('', line)
        line = re.sub(r'^[，。；、\s]+', '', line)
        line = re.sub(r'[，、；]+([。！？])', r'\1', line)
        line = re.sub(r'([，。；])[,，。；\s]+', r'\1', line)
        if line.strip(' ，。；、.'):
            lines.append(line.strip())
    return '\n'.join(lines)


TAG_NOISE = re.compile(
    r'https?://|@|\b010-\d|\b86-10-|\b\d{4}\s*[-–~至]\s*(?:\d{4}|至今)|\b(?:19|20)\d{2}\s*[:：]|'
    r'版权所有|网站地图|联系我们|官方微信|静园\d*号|燕园|邮编|ICP备|备案号|杰出论文奖|最佳论文奖|'
    r'^(?:办公电话|联系电话|电子邮箱|电子邮件|办公地点|办公地址|分工|课题组网站|课题组主页|实验室网站|'
    r'科研/教育经历|教育经历|工作经历|讲授课程|研究成果概况|主要荣誉与获奖|主要学术任职|论文成果|专利|'
    r'近期部分论文|近五年发表的代表性论文|代表性期刊论文|代表性科研论文|代表性论文|'
    r'代表性学术论著|程序委员会|组织委员会|学术兼职|包括|其中|发表.*论文|\d+\s*[:：])', re.I)


def is_direction_stop(value):
    stripped = (value or '').strip().rstrip('：:')
    return bool(not stripped or SECTION_HEADING.fullmatch(stripped) or TAG_NOISE.search(value or ''))


def clean_direction_term(term):
    term = (term or '').strip(' \t、；;，:：。.')
    if (len(term) < 2 or len(term) > 35 or TAG_NOISE.search(term)
            or SECTION_HEADING.fullmatch(term) or re.fullmatch(r'[\d\W_]+', term)):
        return ''
    return term


def direction_items(value):
    """Return concise terms, or the short headings of numbered research areas."""
    if is_direction_stop(value):
        return [], []
    narrative = (len(value) > 45 or bool(re.search(r'。|，.*，|[.!?]$', value))
                 or len(NUMBER.findall(value)) > 1 or bool(DIRECTION_SENTENCE.match(value)))
    if narrative:
        parts = NUMBER.split(value)
        topics = [re.split(r'[:：。；，、]', part, 1)[0].strip() for part in parts[1:]]
        return [], [part for part in topics if 0 < len(part) <= 45 and not TAG_NOISE.search(part)]
    first_number = NUMBER.match(value)
    if first_number:
        value = value[first_number.end():]
    parts = [clean_direction_term(part) for part in re.split(r'[、；;，]', value)]
    return [part for part in parts if part], []


def _lines(content):
    # Isolate semantic headings without splitting inline markup in ordinary prose.
    for node in content.find_all(['strong', 'b']):
        if SECTION_HEADING.fullmatch(node.get_text(' ', strip=True)):
            node.insert_before('\n')
            node.insert_after('\n')
    for line in _text(content, mark_headings=True).split('\n'):
        line = line.strip(' \t\r')
        if line:
            yield line.lstrip('\x1e').strip(), line.startswith('\x1e')


def _label_value(line):
    match = LABEL.match(line)
    if match:
        return match.lastgroup, line[match.end():].strip()
    return None, None


def profile_fields(soup, evidence, selectors=None, *, name='', department_as_major=True, plain_text=None):
    content = clean_content(soup) if soup is not None else None
    text = _text(content) if content is not None else (plain_text or '')
    lines = list(_lines(content)) if content is not None else [(line.strip(), False)
                                                               for line in text.splitlines() if line.strip()]
    matches = {field: [] for field in FIELD_LABELS}
    bio, nearby, paragraphs = [], [], []
    section = pending = None

    def add(field, value, snippet=None):
        if value:
            matches[field].append((value, snippet or value))

    if content is not None:
        for row in content.find_all('tr'):
            cells = row.find_all(['td', 'th'], recursive=False)
            for label, value in zip(cells[::2], cells[1::2]):
                label = label.get_text(' ', strip=True).rstrip('：:')
                field, _ = _label_value(label + '：')
                if field in FIELD_LABELS:
                    add(field, value.get_text(' ', strip=True))

    for index, (line, heading) in enumerate(lines):
        section_match = SECTION_HEADING.fullmatch(line)
        label, value = _label_value(line)
        if section_match or heading or label:
            pending = None
            section = None
        if section_match:
            section = section_match.lastgroup
            continue
        if label:
            if not value:
                if label in SECTIONS:
                    section = label
                else:
                    pending = (label, line)
                continue
            labels = list(LABEL.finditer(line))
            for part, end in zip(labels, [m.start() for m in labels[1:]] + [len(line)]):
                field = part.lastgroup
                candidate = line[part.end():end].strip(' ，；;')
                if field == 'current' and candidate:
                    snippet = line[part.start():end].strip(' ，；;')
                    add('description', snippet)
                    nearby.append(snippet)
                elif field in FIELD_LABELS:
                    add(field, candidate)
                    if field == 'description' and candidate:
                        bio.append(candidate)
            continue
        if pending:
            field, label_line = pending
            if field in FIELD_LABELS:
                add(field, line)
            elif field == 'current':
                add('description', '现任：' + line, label_line + '\n' + line)
                nearby.append(line)
            pending = None
            continue
        if section in SECTIONS:
            add(section, line)
            if section == 'description':
                bio.append(line)
        if section is None and index < 120:
            compact_line = CJK_SPACES.sub('', line)
            if name and (compact_line.casefold() == name.casefold() or (
                    index > 0 and compact_line.casefold().startswith(name.casefold()) and len(compact_line) <= len(name) + 16)):
                nearby.extend(candidate for candidate, _ in lines[max(index - 1, 0):index + 5])
            prev_unclosed = bool(
                paragraphs and (
                    paragraphs[-1].count('(') > paragraphs[-1].count(')')
                    or paragraphs[-1].count('（') > paragraphs[-1].count('）')
                    or not re.search(r'[。！？.!?；;）)]$', paragraphs[-1].strip())
                )
            )
            if prev_unclosed and len(line) >= 12 and not TAG_NOISE.search(line):
                sep = ' ' if paragraphs[-1][-1].isascii() and line[0].isascii() else ''
                paragraphs[-1] = paragraphs[-1] + sep + line
            elif len(line) >= 16 and (BIO_START.match(line) or (
                    name and compact_line.startswith(name) and re.search(r'[，。,.]', line))):
                paragraphs.append(line)

    if department_as_major:
        matches['major'].extend(matches['department'] + matches['institute'])
    del matches['department']

    for field, selector in (selectors or {}).items():
        if content is None or field not in matches:
            continue
        nodes = content.select(selector)
        if nodes:
            matches[field] = []
            for node in nodes:
                add(field, node.get_text(' ', strip=True))
            if field == 'description':
                bio = [value for value, _ in matches[field]]

    matches['title'] = [(value, snippet) for value, snippet in matches['title']
                        if not re.fullmatch(r'暂无|无|未提供|待补充|N/?A|-|—', value, re.I)]
    if not matches['title']:
        for line in nearby + bio[:2]:
            if re.search(r'曾任|历任|原任|师从|导师为|合作导师', line):
                continue
            match = TITLE.search(line)
            if match:
                add('title', match.group(), line)
                break

    biographies = matches['description'] + [(line, line) for line in paragraphs]
    narratives, directions = [], []
    for value, snippet in matches['research_directions']:
        terms, subtopics = direction_items(value)
        directions.extend((term, snippet) for term in terms)
        if not terms:
            narratives.append((value, snippet))
            for topic in subtopics:
                add('topics', topic, snippet)
    matches['research_directions'] = directions
    biographies = [(objective_description(value), snippet) for value, snippet in biographies]
    narratives = [(objective_description(value), snippet) for value, snippet in narratives]
    biographies = list(dict.fromkeys(pair for pair in biographies if pair[0]))
    narratives = [pair for pair in narratives if pair[0] and pair not in biographies]
    matches['description'] = biographies[:2] + narratives + biographies[2:] if narratives else biographies

    fields, proofs = {}, {}
    for field, candidates in matches.items():
        unique = {}
        for value, snippet in candidates:
            if value:
                unique.setdefault(value, snippet)
        if field in ('research_directions', 'topics', 'academic_services', 'courses'):
            selected = list(unique)
            fields[field] = selected
        elif field == 'description':
            selected = list(unique)[:3]
            fields[field] = '\n'.join(selected) or None
        else:
            selected = list(unique)[:1]
            fields[field] = selected[0] if selected else None
        if selected:
            proofs[field] = [dict(evidence, snippet=unique[value]) for value in selected]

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
