"""客户端只能提交业务字段；其余字段由服务端生成。"""
from pydantic import BaseModel, Field, HttpUrl
from fastapi import HTTPException
from app.models.mentor import Paper
from app.data.directions import DIRECTIONS


class Submission(BaseModel):
    name: str
    title: str
    college: str
    major: str = ''
    research_directions: list[str]
    topics: list[str] = Field(default_factory=list)
    description: str = ''
    homepage_url: HttpUrl | None = None
    papers: list[Paper] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    source_url: HttpUrl | None = None

    def checked(self):
        for field, limit in [('name', 100), ('title', 50), ('college', 100), ('major', 100), ('description', 2000)]:
            value = getattr(self, field).strip()
            if field in ('name', 'title', 'college') and not value:
                raise HTTPException(400, f'{field} 不能为空')
            if len(value) > limit:
                raise HTTPException(400, f'{field} 超过 {limit} 字上限')
            setattr(self, field, value)
        for field, limit in [('research_directions', 50), ('topics', 200), ('tags', 50)]:
            values = [v.strip() for v in getattr(self, field)]
            if any(not v or len(v) > limit for v in values):
                raise HTTPException(400, f'{field} 项目不能为空且长度不得超过 {limit}')
            setattr(self, field, values)
        if not self.research_directions:
            raise HTTPException(400, 'research_directions 至少需要 1 项')
        if not set(self.research_directions) <= DIRECTIONS:
            raise HTTPException(400, 'research_directions 包含未收录的方向')
        if any(not p.title.strip() for p in self.papers):
            raise HTTPException(400, 'papers.title 不能为空')
        return self
