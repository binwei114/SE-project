"""应用依赖注入（第一阶段使用内存示例数据）。"""

from typing import List

from app.models.mentor import Mentor
from app.data.seed_data import SEED_MENTORS


def get_seed_mentors() -> List[Mentor]:
    """返回第一阶段的内存示例导师数据。"""
    return SEED_MENTORS