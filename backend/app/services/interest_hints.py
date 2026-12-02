"""兴趣画像的确定性抽取与检索融合（P4-02 / Issue #102）。

约定（与 #96 对齐，见 `api.md` §4.4）：

- 候选 `interest_suggestions` 只做**建议**：从当前消息中命中 `DIRECTIONS`
  词表的标签，减去已确认标签；后端不自动写入画像，保存只走
  `PUT /api/me/interests`；
- 检索融合只在**当前问题未指明方向**时并入已确认兴趣（问题优先），
  保证"宽泛推荐受画像影响、明确询问另一方向按当前问题回答"；
- 全部为确定性纯函数（无 LLM、无数据库），便于用固定数据做对照测试。
"""

from __future__ import annotations

from typing import List, Sequence

from app.data.directions import DIRECTIONS

__all__ = ["directions_in_text", "suggest_interests", "fuse_interests"]


def directions_in_text(text: str) -> List[str]:
    """按消息中的出现顺序返回命中的词表方向（去重）。"""
    lowered = (text or "").lower()
    hits = [direction for direction in DIRECTIONS if direction.lower() in lowered]
    hits.sort(key=lambda direction: lowered.index(direction.lower()))
    return hits


def suggest_interests(message: str, confirmed: Sequence[str]) -> List[str]:
    """候选兴趣 = 消息中明确出现的方向 − 已确认标签（只建议，不写库）。"""
    confirmed_set = {str(tag).strip() for tag in confirmed}
    return [
        direction for direction in directions_in_text(message)
        if direction not in confirmed_set
    ]


def fuse_interests(search_query: str, message: str, interests: Sequence[str]) -> str:
    """把已确认兴趣并入检索串；当前问题已指明方向时不并入（问题优先）。

    - LLM 改写已把兴趣写进 `search_query` 时不重复追加；
    - 降级路径（`search_query` 即原始消息）同样适用：关键词/向量检索都能
      从并入的标签命中对应导师。
    """
    if not interests or directions_in_text(message):
        return search_query
    missing = [tag for tag in interests if tag not in (search_query or "")]
    if not missing:
        return search_query
    return f"{search_query}（用户已确认研究方向：{'、'.join(missing)}）"
