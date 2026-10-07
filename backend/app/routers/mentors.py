"""导师知识库路由。"""

from typing import Optional

from fastapi import APIRouter, Query
from pydantic import BaseModel

from app.models.mentor import Mentor, MentorFilter
from app.data.seed_data import SEED_MENTORS

router = APIRouter(prefix="/api/mentors", tags=["mentors"])

class ListResponse(BaseModel):
    code: int = 0
    message: str = "ok"
    data: list[Mentor]

class GetResponse(BaseModel):
    code: int = 0
    message: str = "ok"
    data: Mentor


def _get_mentors() -> list[Mentor]:
    """获取导师列表（第一阶段从示例数据读取）。"""
    return SEED_MENTORS


@router.get("", response_model=ListResponse)
@router.get("/", response_model=ListResponse)
def list_mentors(filter: MentorFilter = Query(default=MentorFilter())) -> ListResponse:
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

    return ListResponse(
		code=0,
		message="ok",
		data=mentors[start:end],
	)
#    return mentors[start:end]


@router.get("/{mentor_id}", response_model=GetResponse)
def get_mentor(mentor_id: int) -> GetResponse:
    """导师条目详情（含标签、课题、主页与论文链接）。"""
    mentors = _get_mentors()
    for mentor in mentors:
        if mentor.id == mentor_id:
            return GetResponse(
                code=0,
                message="ok",
                data=mentor
            )
    return GetResponse(
                code=-1,
                message=f"Mentor with id {mentor_id} not found",
                data={}
            )
#	raise ValueError(f"Mentor with id {mentor_id} not found")