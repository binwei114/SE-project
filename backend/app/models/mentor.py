"""导师知识库数据模型。"""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field, HttpUrl


class Paper(BaseModel):
    title: str
    url: HttpUrl


class Mentor(BaseModel):
    id: int
    name: str
    title: str
    college: str
    major: str
    research_directions: List[str] = Field(default_factory=list)
    topics: List[str] = Field(default_factory=list)
    description: str = ""
    homepage_url: Optional[HttpUrl] = None
    papers: List[Paper] = Field(default_factory=list)
    tags: List[str] = Field(default_factory=list)
    status: str = "approved"  # pending / approved / rejected
    created_by: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class MentorSummary(BaseModel):
    """列表页用的轻量摘要。"""
    id: int
    name: str
    title: str
    college: str
    major: str
    research_directions: List[str]
    tags: List[str]


class MentorFilter(BaseModel):
    """筛选参数。"""
    college: Optional[str] = None
    major: Optional[str] = None
    research_direction: Optional[str] = None
    tag: Optional[str] = None
    page: int = 1
    page_size: int = 20