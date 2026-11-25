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
    source_url: Optional[HttpUrl] = None
    status: str = "approved"  # pending / approved / rejected
    created_by: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
