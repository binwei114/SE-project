"""
虚构示例数据——仅用于第一阶段 demo。
所有人物、主页、论文均为虚构，链接使用保留域名 example.com。
"""

from datetime import datetime
from typing import List

from app.models.mentor import Mentor, Paper

SEED_MENTORS: List[Mentor] = [
    Mentor(
        id=1,
        name="张示例",
        title="教授",
        college="信息科学技术学院",
        major="计算机科学与技术",
        research_directions=["计算机体系结构", "存算一体"],
        topics=[
            "面向大模型推理的存算一体加速器架构",
            "近存计算中的数据流调度优化",
        ],
        description="（虚构）课题组 15 人，每年接收 2-3 名本科生参与科研，要求修过计算机组成原理，欢迎对硬件设计有兴趣的学生联系。",
        homepage_url="https://example.com/~zhangshili",
        papers=[
            Paper(
                title="A Processing-in-Memory Accelerator for LLM Inference (虚构)",
                url="https://example.com/papers/zhang-pim-2025",
            ),
            Paper(
                title="Dataflow Scheduling for Near-Memory Computing (虚构)",
                url="https://example.com/papers/zhang-nmc-2024",
            ),
        ],
        tags=["体系结构", "硬件加速", "适合有数字电路基础的学生"],
        status="approved",
        created_by="admin",
        created_at=datetime(2026, 1, 15),
        updated_at=datetime(2026, 9, 1),
    ),
    Mentor(
        id=2,
        name="李演示",
        title="副教授",
        college="信息科学技术学院",
        major="计算机科学与技术",
        research_directions=["自然语言处理", "大语言模型"],
        topics=[
            "检索增强生成中的幻觉抑制",
            "中文领域大模型的知识注入方法",
        ],
        description="（虚构）课题组 20 人，设有面向本科生的科研训练项目，要求具备 Python 与机器学习基础，提供算力支持。",
        homepage_url="https://example.com/~liyanshi",
        papers=[
            Paper(
                title="Mitigating Hallucination in RAG via Citation Grounding (虚构)",
                url="https://example.com/papers/li-rag-2025",
            )
        ],
        tags=["NLP", "大模型", "组内有本科生科研项目"],
        status="approved",
        created_by="admin",
        created_at=datetime(2026, 2, 20),
        updated_at=datetime(2026, 9, 1),
    ),
    Mentor(
        id=3,
        name="王样例",
        title="助理教授",
        college="信息科学技术学院",
        major="软件工程",
        research_directions=["软件工程", "程序分析"],
        topics=[
            "大模型辅助代码生成的可靠性评估",
            "静态程序分析在智能合约审计中的应用",
        ],
        description="（虚构）新入职教师，课题组正在扩张，本科生进组门槛相对灵活，特别适合想尽早参与科研的低年级学生。",
        homepage_url="https://example.com/~wangyangli",
        papers=[
            Paper(
                title="Evaluating Reliability of LLM-Generated Code (虚构)",
                url="https://example.com/papers/wang-llmcode-2025",
            )
        ],
        tags=["软件工程", "AI4SE", "新入职教师、课题组正在扩张"],
        status="approved",
        created_by="admin",
        created_at=datetime(2026, 3, 10),
        updated_at=datetime(2026, 9, 1),
    ),
    Mentor(
        id=4,
        name="赵示例",
        title="副教授",
        college="信息科学技术学院",
        major="信息安全",
        research_directions=["网络安全", "隐私计算"],
        topics=[
            "联邦学习中的隐私保护机制",
            "多方安全计算在数据协作中的应用",
        ],
        description="（虚构）课题组 10 人，侧重理论分析与系统实现，欢迎对隐私保护与安全协议有兴趣的学生。",
        homepage_url="https://example.com/~zhaoshi",
        papers=[
            Paper(
                title="Privacy-Preserving Federated Learning with Differential Privacy (虚构)",
                url="https://example.com/papers/zhao-priv-2025",
            )
        ],
        tags=["安全", "隐私计算", "联邦学习"],
        status="approved",
        created_by="admin",
        created_at=datetime(2026, 4, 5),
        updated_at=datetime(2026, 9, 1),
    ),
    Mentor(
        id=5,
        name="陈演示",
        title="教授",
        college="信息科学技术学院",
        major="计算机科学与技术",
        research_directions=["人工智能", "计算机视觉"],
        topics=[
            "三维视觉与点云处理",
            "自动驾驶场景理解",
        ],
        description="（虚构）课题组 18 人，拥有 GPU 算力池，每年招收 2-4 名本科生，要求具备线性代数与 Python 基础。",
        homepage_url="https://example.com/~chendemo",
        papers=[
            Paper(
                title="Point Cloud Semantic Segmentation via Transformer (虚构)",
                url="https://example.com/papers/chen-pc-2025",
            ),
            Paper(
                title="Scene Understanding for Autonomous Driving (虚构)",
                url="https://example.com/papers/chen-ad-2024",
            ),
        ],
        tags=["AI", "计算机视觉", "三维视觉"],
        status="approved",
        created_by="admin",
        created_at=datetime(2026, 1, 8),
        updated_at=datetime(2026, 9, 1),
    ),
]