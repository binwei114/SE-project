"""
虚构示例数据——仅用于第一阶段 demo。
所有人物、主页、论文均为虚构，链接使用保留域名 example.com。

数据移植自前端临时导师库 frontend/mentors/data.ts（11 位虚构导师），
字段对齐 docs/spec/api.md 第 1.1 节：
- id 由字符串 slug 转为数字（1-11）；
- college 由 collegeId 经学院表解析为名称；
- research_directions 由前端 directions 分类的 mentorIds 归属推导；
- description 对应前端 intro；tags、topics 直接对应；
- 前端 papers 含 {title, year}，API 格式为 {title, url}，year 无对应字段未保留；
- 前端数据无 major、homepage_url：major 统一留空字符串（不虚构，待组内补数据），
  homepage_url 与 papers.url 按 API 约定使用 example.com 占位。
"""

from datetime import datetime
from typing import List

from app.models.mentor import Mentor, Paper

_SEED_TIME = datetime(2026, 10, 1)


def _mentor(
    id: int,
    name: str,
    title: str,
    college: str,
    research_directions: List[str],
    tags: List[str],
    description: str,
    topics: List[str],
    paper_titles: List[str],
    slug: str,
) -> Mentor:
    return Mentor(
        id=id,
        name=name,
        title=title,
        college=college,
        major="",
        research_directions=research_directions,
        topics=topics,
        description=description,
        homepage_url=f"https://example.com/~{slug}",
        papers=[
            Paper(title=t, url=f"https://example.com/papers/{slug}-{i}")
            for i, t in enumerate(paper_titles, 1)
        ],
        tags=tags,
        status="approved",
        created_by="seed",
        created_at=_SEED_TIME,
        updated_at=_SEED_TIME,
    )


SEED_MENTORS: List[Mentor] = [
    _mentor(
        id=1, name="温予", title="副教授", college="未来技术学院",
        research_directions=["生物系统与计算生物学"],
        tags=["医学成像", "生物医学人工智能"],
        description="研究医学影像的计算分析方法，探索机器学习在生物医学数据理解中的应用。",
        topics=["医学影像的表示学习"],
        paper_titles=["医学影像的联合表示方法（示例）"],
        slug="wen-yu",
    ),
    _mentor(
        id=2, name="叶衡", title="助理教授", college="电子学院",
        research_directions=["信息、数据、网络与通信科学", "信号处理"],
        tags=["信号处理", "通信系统"],
        description="研究通信系统中的信号处理方法，关注复杂环境下的信息传输与感知。",
        topics=["无线信号的联合感知"],
        paper_titles=["无线信号的鲁棒估计（示例）"],
        slug="ye-heng",
    ),
    _mentor(
        id=3, name="宋研", title="副教授", college="集成电路学院",
        research_directions=["集成电路"],
        tags=["集成电路", "低功耗设计"],
        description="研究集成电路设计，关注计算与传感任务中的低功耗实现。",
        topics=["低功耗计算电路"],
        paper_titles=["低功耗计算单元设计（示例）"],
        slug="song-yan",
    ),
    _mentor(
        id=4, name="顾安", title="教授", college="软件与微电子学院",
        research_directions=["程序设计系统"],
        tags=["软件工程", "程序分析"],
        description="研究软件开发与分析方法，关注软件系统的可靠性与维护。",
        topics=["自动化程序分析"],
        paper_titles=["面向软件维护的程序分析（示例）"],
        slug="gu-an",
    ),
    _mentor(
        id=5, name="陆行", title="助理教授", college="智能学院",
        research_directions=["人工智能", "控制、智能系统与机器人"],
        tags=["具身智能", "机器人学习", "强化学习"],
        description="研究智能体与物理环境的交互，探索机器人从视觉观察和操作经验中学习技能的方法，关注感知、决策与动作之间的联系。",
        topics=["视觉与动作联合建模", "机器人操作技能的仿真到现实迁移"],
        paper_titles=["基于视觉反馈的机器人操作学习（示例）"],
        slug="lu-xing",
    ),
    _mentor(
        id=6, name="林知远", title="教授", college="计算机学院",
        research_directions=["人工智能", "操作系统与网络"],
        tags=["机器学习", "高效训练", "分布式计算"],
        description="围绕机器学习模型的训练与部署开展研究，关注算法效率与计算系统之间的联系，探索适用于大规模数据的学习方法。",
        topics=["面向资源受限场景的模型压缩方法", "分布式学习中的计算与通信优化"],
        paper_titles=["面向分布式训练的自适应任务调度（示例）", "低资源场景下的模型压缩方法（示例）"],
        slug="lin-zhiyuan",
    ),
    _mentor(
        id=7, name="沈悦", title="副教授", college="智能学院",
        research_directions=["人工智能"],
        tags=["计算机视觉", "多模态学习", "表示学习"],
        description="研究视觉数据的表示与理解，关注图像、文本等多种信息之间的关联，以及少量标注条件下的模型学习。",
        topics=["图像与文本的联合表示学习", "少样本视觉识别"],
        paper_titles=["少样本条件下的跨模态表示学习（示例）"],
        slug="shen-yue",
    ),
    _mentor(
        id=8, name="周景", title="教授", college="计算机学院",
        research_directions=["人工智能", "信息、数据、网络与通信科学"],
        tags=["自然语言处理", "信息检索", "知识增强"],
        description="研究文本理解与信息检索，关注如何从文档中定位相关知识，并在语言模型应用中提供可追溯的信息依据。",
        topics=["检索增强生成的证据组织", "长文档语义检索"],
        paper_titles=["长文档检索中的证据定位（示例）"],
        slug="zhou-jing",
    ),
    _mentor(
        id=9, name="许清", title="副教授", college="计算机学院",
        research_directions=["数据库管理系统", "操作系统与网络"],
        tags=["数据库", "存储系统", "查询优化"],
        description="研究数据管理与存储系统，关注复杂查询的执行效率，以及数据访问模式与底层存储结构之间的关系。",
        topics=["混合负载下的查询优化", "面向分析任务的存储布局"],
        paper_titles=["混合负载下的自适应查询执行（示例）"],
        slug="xu-qing",
    ),
    _mentor(
        id=10, name="陈墨", title="教授", college="数学科学学院",
        research_directions=["安全", "理论"],
        tags=["算法设计", "复杂性", "密码学"],
        description="研究算法设计与计算问题的理论边界，关注组合优化问题，以及安全计算中的算法与复杂性分析。",
        topics=["组合优化的近似算法", "隐私计算中的算法分析"],
        paper_titles=["约束组合优化的近似方法（示例）"],
        slug="chen-mo",
    ),
    _mentor(
        id=11, name="江宁", title="助理教授", college="前沿交叉学科研究院",
        research_directions=["计算机图形学", "人机交互"],
        tags=["人机交互", "可视化", "交互设计"],
        description="研究人如何借助交互工具理解复杂信息，关注数据可视化与交互系统的设计和实验评估。",
        topics=["科研文献的交互可视化", "探索式数据分析工具"],
        paper_titles=["面向文献探索的交互可视化工具（示例）"],
        slug="jiang-ning",
    ),
    # 体系结构方向：为对话验收用例 C1（单导师命中）/C3（多出处比较）提供检索目标
    _mentor(
        id=12, name="秦朗", title="教授", college="计算机学院",
        research_directions=["计算机体系结构与工程"],
        tags=["体系结构", "硬件加速", "存算一体"],
        description="研究面向大模型推理的硬件加速结构，关注计算与存储之间的数据搬移开销，欢迎修过计算机组成原理、对硬件设计有兴趣的学生联系。",
        topics=["面向大模型推理的存算一体加速器结构", "近存计算中的数据流调度优化"],
        paper_titles=["面向大模型推理的存算一体加速结构（示例）", "近存计算的数据流调度优化（示例）"],
        slug="qin-lang",
    ),
    _mentor(
        id=13, name="季远", title="副教授", college="计算机学院",
        research_directions=["计算机体系结构与工程", "操作系统与网络"],
        tags=["体系结构", "并行计算"],
        description="研究多核与众核处理器的体系结构，关注缓存一致性与片上互连的性能瓶颈。",
        topics=["多核处理器的缓存一致性协议", "片上网络的拥塞控制"],
        paper_titles=["众核处理器缓存一致性协议研究（示例）"],
        slug="ji-yuan",
    ),
]
