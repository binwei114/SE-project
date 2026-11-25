"""Normalize faculty names without changing spacing in Latin names."""

from __future__ import annotations

import re

ACADEMIC_TITLES = (
    '长聘副教授', '长聘教授', '助理教授', '实践教授', '客座教授', '副教授', '教授',
    '特聘研究员', '助理研究员', '副研究员', '研究员', '高级工程师', '讲师',
)
TITLE_PATTERN = '|'.join(ACADEMIC_TITLES)
CJK = r'\u4e00-\u9fff'
CJK_SPACES = re.compile(rf'(?<=[{CJK}])\s+(?=[{CJK}])')


def clean_person_name(raw_name: str) -> tuple[str, str | None]:
    name = ' '.join(raw_name.split())
    title = None
    if re.search(rf'[{CJK}]', name):
        name = name.rstrip('.').rstrip()
        match = re.fullmatch(rf'([{CJK}· ]+) ({TITLE_PATTERN})', name)
        if match:
            name, title = match.groups()
        name = CJK_SPACES.sub('', name.strip())
    return name, title
