"""导师知识库路由。"""

from typing import Optional

from fastapi import APIRouter, Query

from app.models.mentor import Mentor, MentorFilter
from app.data.seed_data import SEED_MENTORS

router = APIRouter(prefix="/api/mentors", tags=["mentors"])


def _get_mentors() -> list[Mentor]:
    """获取导师列表（第一阶段从示例数据读取）。"""
    return SEED_MENTORS


@router.get("/", response_model=list[Mentor])
def list_mentors(filter: MentorFilter = Query(default=MentorFilter())) -> list[Mentor]:
    """分页列出导师条目，支持按学院、研究方向、标签筛选。"""
    mentors = _get_mentors()

    if filter.college:
        mentors = [m for m in mentors if filter.college in m.college]
    if filter.major:
        mentors = [m for m in mentors if filter.major in m.major]
    if filter.research_direction:
        mentors = [
            m
            for m in mentors
            if filter.research_direction in m.research_directions
        ]
    if filter.tag:
        mentors = [m for m in mentors if filter.tag in m.tags]

    start = (filter.page - 1) * filter.page_size
    end = start + filter.page_size
    return mentors[start:end]


@router.get("/{mentor_id}", response_model=Mentor)
def get_mentor(mentor_id: int) -> Mentor:
    """导师条目详情（含标签、课题、主页与论文链接）。"""
    mentors = _get_mentors()
    for mentor in mentors:
        if mentor.id == mentor_id:
            return mentor
    raise ValueError(f"Mentor with id {mentor_id} not found")