"""导师知识库路由（对齐 docs/api.md 第 1 节，路径不含尾斜杠，统一信封）。"""

from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from app.core.errors import ok
from app.models.mentor import Mentor
from app.data.seed_data import SEED_MENTORS

router = APIRouter(prefix="/api/mentors", tags=["mentors"])


def _get_mentors() -> list[Mentor]:
    """获取导师列表（第一阶段从示例数据读取）。"""
    return SEED_MENTORS

@router.get("")
def list_mentors(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    college: Optional[str] = Query(default=None),
    research_direction: Optional[str] = Query(default=None),
    tag: Optional[str] = Query(default=None),
) -> dict:
    """分页列出导师条目，支持按学院、研究方向、标签筛选。"""
    mentors = _get_mentors()

    if college:
        mentors = [m for m in mentors if college in m.college]
    if research_direction:
        mentors = [
            m
            for m in mentors
            if any(research_direction in d for d in m.research_directions)
        ]
    if tag:
        mentors = [m for m in mentors if any(tag in t for t in m.tags)]

    total = len(mentors)
    start = (page - 1) * page_size
    items = [m.model_dump(mode="json") for m in mentors[start : start + page_size]]
    return ok({"items": items, "total": total, "page": page, "page_size": page_size})


@router.get("/{mentor_id}")
def get_mentor(mentor_id: int) -> dict:
    """导师条目详情（含标签、课题、主页与论文链接）。"""
    for mentor in _get_mentors():
        if mentor.id == mentor_id:
            return ok(mentor.model_dump(mode="json"))
    return {
    "code": 404,
    "message": "导师条目不存在"
}
#	raise HTTPException(status_code=404, detail="导师条目不存在")
