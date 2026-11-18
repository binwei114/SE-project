"""相关性闸门：用已抓取的官网条目页正文判断是否属于 CS／DS／EE／AI 范围。

闸门不额外抓页面、不调模型。没有条目页时返回 `unknown` 而不是 `reject`：判定不了不等于
不相关，这类记录直接进入补全（对应 182 条无个人页的记录）。
"""

from __future__ import annotations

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
)


def evaluate(text: Optional[str], url: Optional[str]) -> Dict[str, Any]:
    if not text or not text.strip():
        return {'status': 'unknown', 'quote': None, 'source_url': url, 'terms': []}
    lowered = text.lower()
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
