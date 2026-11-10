"""第二阶段 F1/F4 可复跑验收脚本（#40）。

前置：已配置 DATABASE_URL，且目标库已执行 `alembic upgrade head` 并导入 13 位种子
（`python -m app.db.seed --skip-embedding` 即可；F1 关键词检索不要求向量）。

运行：

    cd backend
    export DATABASE_URL='postgresql+asyncpg://.../mentor_db_test'
    export EMBEDDING_PROVIDER=none
    python scripts/acceptance_phase2.py

脚本通过 FastAPI TestClient 调用真实路由和数据层，不模拟 HTTP；结束后删除自建条目
和会话，保留种子数据。F1 覆盖多轮、无结果、410；F4 覆盖提交→待审→通过→公开→
下架→恢复→驳回。
"""

from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path
from typing import List, Set

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

# 验收默认数据库模式、关闭审核鉴权、避免外部 embedding 调用；用户显式设置时不覆盖。
os.environ.setdefault("USE_SEED_DATA", "false")
os.environ.setdefault("REVIEW_AUTH_ENABLED", "false")
os.environ.setdefault("EMBEDDING_PROVIDER", "none")

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import delete  # noqa: E402

from app.db.models import ChatSession, Mentor, MentorEmbedding, ReviewRecord  # noqa: E402
from app.db.session import session_scope  # noqa: E402
from app.main import app  # noqa: E402


class Report:
    def __init__(self) -> None:
        self.failures: List[str] = []
        self.warnings: List[str] = []

    def check(self, name: str, condition: bool, detail: str = "") -> None:
        print(("PASS" if condition else "FAIL"), name, detail)
        if not condition:
            self.failures.append(f"{name}: {detail}")

    def warn(self, message: str) -> None:
        print("WARN", message)
        self.warnings.append(message)


async def _cleanup_mentor(mentor_id: int) -> None:
    async with session_scope() as session:
        await session.execute(
            delete(MentorEmbedding).where(MentorEmbedding.mentor_id == mentor_id)
        )
        await session.execute(
            delete(ReviewRecord).where(ReviewRecord.mentor_id == mentor_id)
        )
        await session.execute(delete(Mentor).where(Mentor.id == mentor_id))


async def _cleanup_sessions(session_ids: Set[str]) -> None:
    if not session_ids:
        return
    async with session_scope() as session:
        await session.execute(
            delete(ChatSession).where(
                ChatSession.session_id.in_([uuid.UUID(sid) for sid in session_ids])
            )
        )


def _data(response):
    body = response.json()
    return body.get("data", {}) if body.get("code") == 0 else {}


def main() -> int:
    report = Report()
    mentor_id: int | None = None
    session_ids: Set[str] = set()

    with TestClient(app) as client:
        listed = client.get("/api/mentors", params={"page_size": 1})
        report.check("数据库可用（GET /api/mentors）", listed.status_code == 200, listed.text[:200])
        if listed.status_code == 200:
            total = listed.json()["data"]["total"]
            report.check(
                "知识库有种子数据",
                total > 0,
                f"total={total}；请先执行 python -m app.db.seed --skip-embedding",
            )

        # ---------------------------------------------------------------- F4
        name = f"验收脚本导师-{uuid.uuid4().hex[:8]}"
        submitted = client.post(
            "/api/mentors",
            json={
                "name": name,
                "title": "教授",
                "college": "验收测试学院",
                "research_directions": ["人工智能"],
                "topics": ["验收测试课题"],
                "source_url": "https://example.com/acceptance",
            },
        )
        report.check("F4 提交返回 201", submitted.status_code == 201, submitted.text[:200])
        if submitted.status_code == 201:
            mentor_id = submitted.json()["data"]["id"]
            report.check(
                "F4 提交状态为 pending",
                submitted.json()["data"]["status"] == "pending",
            )

            pending = client.get("/api/review/pending", params={"page_size": 100})
            pending_ids = [item["id"] for item in _data(pending).get("items", [])]
            report.check("F4 待审列表可见", mentor_id in pending_ids, f"id={mentor_id}")

            detail = client.get(f"/api/review/{mentor_id}")
            records = _data(detail).get("review_records", [])
            report.check(
                "F4 审核详情含 submit 记录",
                any(record.get("decision") == "submit" for record in records),
            )

            approved = client.post(f"/api/review/{mentor_id}/approve")
            approved_data = _data(approved)
            report.check(
                "F4 approve 成功",
                approved.status_code == 200
                and approved_data.get("status") == "approved",
                approved.text[:200],
            )
            report.check(
                "F4 索引状态为 ready/failed",
                approved_data.get("embedding_status") in {"ready", "failed"},
                str(approved_data.get("embedding_status")),
            )

            public = client.get(f"/api/mentors/{mentor_id}")
            report.check("F4 通过后公开可见", public.status_code == 200, public.text[:200])

            withdrawn = client.post(
                f"/api/review/{mentor_id}/withdraw", json={"reason": "验收下架"}
            )
            report.check(
                "F4 withdraw 成功",
                withdrawn.status_code == 200
                and _data(withdrawn).get("status") == "withdrawn",
                withdrawn.text[:200],
            )
            report.check(
                "F4 下架后公开 404",
                client.get(f"/api/mentors/{mentor_id}").status_code == 404,
            )

            restored = client.post(f"/api/review/{mentor_id}/restore")
            report.check(
                "F4 restore 回到 pending",
                restored.status_code == 200
                and _data(restored).get("status") == "pending",
                restored.text[:200],
            )
            report.check(
                "F4 恢复后仍未公开",
                client.get(f"/api/mentors/{mentor_id}").status_code == 404,
            )

            rejected = client.post(
                f"/api/review/{mentor_id}/reject", json={"reason": "验收驳回"}
            )
            report.check(
                "F4 reject 成功",
                rejected.status_code == 200
                and _data(rejected).get("status") == "rejected",
                rejected.text[:200],
            )

        # ---------------------------------------------------------------- F1
        first = client.post("/api/chat", json={"message": "我想做体系结构方向的研究"})
        first_data = _data(first)
        report.check("F1 首轮对话 200", first.status_code == 200, first.text[:200])
        session_id = first_data.get("session_id")
        if session_id:
            session_ids.add(session_id)
        report.check("F1 返回后端签发的 session_id", bool(session_id), str(session_id))
        references = first_data.get("references", [])
        report.check("F1 返回 references 列表", isinstance(references, list))
        if not references:
            report.warn("F1 首轮未召回 references；请确认种子数据与检索词")
        else:
            report.check(
                "F1 引用含 mentor_id/snippet/reason/url",
                all(
                    {"mentor_id", "snippet", "reason", "url"} <= set(item)
                    for item in references
                ),
            )

        second = client.post(
            "/api/chat",
            json={"message": "他的课题是什么？", "session_id": session_id},
        )
        second_data = _data(second)
        report.check("F1 多轮对话 200", second.status_code == 200, second.text[:200])
        report.check(
            "F1 多轮复用 session_id",
            second_data.get("session_id") == session_id,
            f"{session_id} -> {second_data.get('session_id')}",
        )
        if second_data.get("no_relevant_info"):
            report.warn(
                "F1 第二轮未召回条目：未配置 LLM 时 query_rewriter 无法消解「他」；"
                "真实多轮语义需配置 LLM 后复跑"
            )

        no_info = client.post("/api/chat", json={"message": "食堂哪个窗口好吃"})
        no_info_data = _data(no_info)
        report.check(
            "F1 无结果返回 no_relevant_info=true",
            no_info.status_code == 200
            and no_info_data.get("no_relevant_info") is True
            and no_info_data.get("references") == [],
            no_info.text[:200],
        )

        expired = client.post(
            "/api/chat",
            json={"message": "过期会话", "session_id": str(uuid.uuid4())},
        )
        report.check(
            "F1 未知会话返回 410",
            expired.status_code == 410
            and expired.json()["message"] == "会话已失效，请开启新会话",
            expired.text[:200],
        )

        # ---------------------------------------------------------------- 清理
        if mentor_id is not None:
            client.portal.call(_cleanup_mentor, mentor_id)
        client.portal.call(_cleanup_sessions, session_ids)

    print()
    print(f"结果：{len(report.failures)} failed / {len(report.warnings)} warnings")
    return 1 if report.failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
