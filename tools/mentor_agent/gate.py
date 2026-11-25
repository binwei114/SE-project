"""相关性闸门：用已抓取的官网条目页正文判断是否属于 CS／DS／EE／AI 范围。

闸门不额外抓页面、不调模型。没有条目页时返回 `unknown` 而不是 `reject`：判定不了不等于
不相关，这类记录直接进入补全（对应 182 条无个人页的记录）。
"""

from __future__ import annotations

import re
from typing import Any, Dict, Optional

# 只收与 CS／DS／EE／AI 直接相关的词；不含"数学""统计""优化"这类跨领域泛词，
# 否则数学学院会整体放行。
STRONG_TERMS = (
    '人工智能', '机器学习', '深度学习', '计算机', '算法', '软件', '数据库', '数据挖掘',
    '大数据', '数据科学', '计算机网络', '网络与', '分布式', '并行计算', '体系结构',
    '操作系统', '程序语言', '编译', '信息安全', '网络安全', '密码学', '密码',
    '计算机视觉', '自然语言处理', '语音', '模式识别', '机器人', '多模态', '强化学习',
    '芯片', '集成电路', '微电子', '半导体', '电路与系统', '信号处理', '通信',
    '无线', '光通信', '电子工程', '电子信息', '信息处理', '智能系统', '智能科学',
    'machine learning', 'computer vision', 'artificial intelligence', 'computer science',
    'natural language', 'neural network', 'reinforcement learning', 'signal processing',
    'integrated circuit', 'microelectronics', 'robotics', 'data mining', 'distributed system',
    '生物医学', '医学成像', '医学影像', '计算生物', '生物信息', '脑科学', '神经科学',
    '分子医学', '定量生物', '钙信号', '光子', '光电子', '电磁', '微波', '量子电子', '信息论',
    '统计学习', '数理统计', '统计计算', '量子计算', '碳纳米管', '图论', '组合数学',
    '人机交互', '程序设计', '自动驾驶', '无人机', '隐私计算', '区块链', '高性能计算',
    'medical imaging', 'biomedical', 'computational biology', 'bioinformatics', 'neuroscience',
    'quantitative biology', 'photonics', 'optoelectronics', 'electromagnetics',
    'quantum electronics', 'statistical learning', 'mathematical statistics',
    '基因组', '蛋白质组', '神经影像', '图形学', '虚拟现实', '交互设计', '数据管理',
    '具身智能', '云计算', '边缘计算', '存算一体', 'fpga', 'cmos',
    'genomics', 'medical image analysis', 'virtual reality', 'human-computer interaction',
    'computer architecture', 'cloud computing', 'software engineering', 'cryptography',
)


UNIT_NAMES = re.compile(r'计算机(?:科学技术)?学院|软件与微电子学院|人工智能研究院|集成电路学院|智能学院')


def evaluate(text: Optional[str], url: Optional[str]) -> Dict[str, Any]:
    if not text or not text.strip():
        return {'status': 'unknown', 'quote': None, 'source_url': url, 'terms': []}
    lowered = UNIT_NAMES.sub('', text).lower()
    hits = [term for term in STRONG_TERMS if term.lower() in lowered]
    if not hits:
        return {'status': 'reject', 'quote': None, 'source_url': url, 'terms': []}

    quote = _quote_for(text, hits[0])
    return {'status': 'pass', 'quote': quote, 'source_url': url, 'terms': hits[:8]}


def _quote_for(text: str, term: str, width: int = 60) -> str:
    index = text.lower().find(term.lower())
    if index < 0:
        return text[:width]
    start = max(0, index - width // 2)
    end = min(len(text), index + len(term) + width // 2)
    return ' '.join(text[start:end].split())
