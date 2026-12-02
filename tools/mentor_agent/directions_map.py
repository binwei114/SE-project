"""Map explicitly mentioned research interests to the project taxonomy."""

from __future__ import annotations

import re
from typing import Sequence

STANDARD_DIRECTIONS = (
    '生物系统与计算生物学', '信息、数据、网络与通信科学', '信号处理', '集成电路',
    '程序设计系统', '人工智能', '控制、智能系统与机器人', '操作系统与网络',
    '数据库管理系统', '安全', '理论', '计算机图形学', '人机交互', '计算机体系结构与工程',
)

# Specific terms carry more weight than nearby, broader keywords. Match English at word boundaries.
TERMS = (
    ('计算生物学|生物信息|生物医学|医学成像|医学影像|脑科学|分子医学|定量生物|钙信号|'
     'computational biology|bioinformatics|biomedical|medical imaging|medical image analysis|molecular medicine|quantitative biology|'
     'neuroscience|calcium signaling',
     '神经(?!网络)|基因|蛋白质|线粒体|组学|脑机接口|'
     'neurobiology|genomics|genetics|protein|mitochondria'),
    ('通信|信息论|光子|光电子|电磁|微波|量子电子|数据科学|数据挖掘|信息检索|'
     'communications?|information theory|photonics|optoelectronics|electromagnetics|microwave|'
     'quantum electronics|data science|data mining|information retrieval',
     '无线|移动计算|社交网络|感知网络|物联网|光学|wireless|mobile computing|social networks?|optics'),
    ('信号处理|图像处理|时频分析|阵列处理|雷达信号|压缩感知|数字信号|'
     'signal processing|image processing|time-frequency analysis|compressed sensing|array processing',
     '医学成像|语音增强|电磁成像|图像重建|雷达|数字通信|medical imaging|signal reconstruction|radar'),
    ('集成电路|微电子|半导体|碳纳米管|电路设计|芯片|CMOS|EDA|MEMS|ASIC|VLSI|'
     'integrated circuits?|microelectronics?|semiconductors?|carbon nanotubes?|chip design|'
     'electronic design automation',
     '器件|纳米电子|微纳加工|晶体管|射频电路|transistors?|electronic devices?|nanoelectronics'),
    ('程序设计系统|软件工程|程序语言|编程语言|编译|程序分析|形式化|程序验证|'
     'programming languages?|software engineering|compilers?|program analysis|formal methods?|formal verification',
     '软件测试|软件质量|程序设计|软件开发|software testing|software quality|program synthesis'),
    ('人工智能|机器学习|深度学习|大模型|自然语言处理|计算机视觉|多模态|强化学习|生成模型|'
     'artificial intelligence|machine learning|deep learning|large language models?|NLP|LLMs?|'
     'natural language processing|computer vision|multimodal|reinforcement learning|generative models?',
     '智能|语音|模式识别|神经网络|目标检测|知识表示|智能推理|AI|speech|pattern recognition|neural networks?'),
    ('机器人|具身智能|自动驾驶|无人机|智能控制|运动控制|最优控制|控制理论|'
     'robotics?|embodied ai|embodied intelligence|autonomous driving|self-driving|UAVs?|optimal control|control theory',
     '控制系统|智能系统|控制|多智能体|自主系统|control systems?|intelligent systems?|multi-agent|drones?'),
    ('操作系统|操作系統|分布式|云计算|边缘计算|服务计算|计算机网络|系统软件|'
     'operating systems?|distributed systems?|distributed computing|cloud computing|edge computing|'
     'service computing|computer networks?|systems software',
     '网络协议|网络系统|虚拟化|容器|network protocols?|networked systems?|virtualization'),
    ('数据库|数据管理|大数据系统|知识图谱|数据治理|'
     'databases?|data management|big data systems?|knowledge graphs?|data governance',
     '数据挖掘|信息检索|数据存储|data mining|information retrieval|data storage'),
    ('网络安全|信息安全|系统安全|软件安全|数据安全|人工智能安全|大模型安全|硬件安全|芯片安全|通信安全|安全与隐私|密码|隐私计算|隐私保护|区块链|'
     'software security|cybersecurity|network security|system security|data security|hardware security|cryptography|privacy[- ]preserving|blockchain',
     '可信计算|信息隐藏|数字取证|漏洞|入侵检测|攻击与防御|trustworthy computing|trusted computing|digital forensics|vulnerability|intrusion detection'),
    ('算法|复杂性|组合数学|图论|运筹|统计学习|数理统计|最优化|量子计算理论|'
     'algorithms?|computational complexity|combinatorics|graph theory|operations research|'
     'statistical learning|mathematical statistics|optimization|quantum computing theory',
     '概率图模型|统计推断|随机过程|统计计算|statistical inference|stochastic processes|statistical computing'),
    ('图形学|三维视觉|渲染|几何处理|虚拟现实|三维重建|'
     'computer graphics|3d vision|rendering|geometry processing|virtual reality|3d reconstruction',
     '可视化|增强现实|数字人|动画|visuali[sz]ation|augmented reality|animation'),
    ('人机交互|交互设计|可穿戴|普适计算|协同计算|可视化分析|'
     'human[-– ]computer interaction|interaction design|wearable|ubiquitous computing|'
     'collaborative computing|visual analytics|HCI',
     '用户界面|用户体验|交互技术|脑机接口|user interfaces?|user experience|brain[-– ]computer interfaces?'),
    ('体系结构|高性能计算|并行计算|存算一体|FPGA|加速器|'
     'computer architecture|processor architecture|high[- ]performance computing|parallel computing|'
     'in[- ]memory computing|accelerators?',
     '异构计算|硬件设计|处理器|硬件系统|heterogeneous computing|hardware design|processors?'),
)


def _pattern(phrase):
    if phrase.isascii():
        phrase = r'(?<![a-z0-9])(?:' + phrase + r')(?![a-z0-9])'
    return re.compile(phrase, re.I)


KEYWORDS = tuple(tuple((_pattern(phrase), strength)
                       for group, strength in zip(groups, (4, 2))
                       for phrase in group.split('|'))
                 for groups in TERMS)


def map_to_standard_directions(raw_directions: Sequence[str], topics: Sequence[str],
                               description: str = '', unit: str = '', major: str = '') -> list[str]:
    contexts = (('\n'.join(raw_directions), 6), ('\n'.join(topics), 4),
                (description, 3), (major, 2), (unit, 1))
    scores = []
    for direction, keywords in zip(STANDARD_DIRECTIONS, KEYWORDS):
        if direction in raw_directions:
            scores.append((direction, 100))
            continue
        score = 0
        has_research_match = False
        for index, (text, weight) in enumerate(contexts):
            hits = sorted((strength for pattern, strength in keywords if pattern.search(text)), reverse=True)
            if hits:
                has_research_match |= index < 4
                score += hits[0] * weight + min(sum(hits[1:]), 6)
        # A school name can support a research match but cannot establish one by itself.
        if score >= 4 and has_research_match:
            scores.append((direction, score))
    return [direction for direction, _ in sorted(scores, key=lambda item: -item[1])[:4]]
