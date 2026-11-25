"""P3-B2 业务鉴权验收测试（对齐 `docs/process/phase3/acceptance.md` A4/A5/A6 草案判据）。

- A4 对话用户隔离：双账号交叉拒绝、旧匿名会话不可认领、拒绝无副作用、410/401 不混淆；
- A5 提交者/审计与公开响应：`user:<UUID>` 入库、伪造身份无效、公开输出不泄露邮箱；
- A6 审核无匿名旁路：双凭证矩阵、旧开关不旁路、本人限制先于幂等、拒绝无副作用。
"""
import uuid
from uuid import uuid4

import pytest
from sqlalchemy import func, select, text, update

from app.core.config import settings
from conftest import (
    ADMIN_TOKEN_TEST,
    ADMIN_HEADERS,
    ORIGIN_HEADERS,
    auth_env,
    login_user,
    logout_user,
)

pytestmark = pytest.mark.usefixtures("db_ready")

REVIEW_ROUTES = ['/pending', '/1', '/1/approve', '/1/reject', '/1/withdraw', '/1/restore']


# --------------------------------------------------------------------------- DB 辅助


async def _insert_anonymous_session():
    """造一条 `user_id=NULL` 的历史匿名会话（契约 A.4.2：不可认领）。"""
    from app.db.models import ChatSession
    from app.db.session import session_scope
    async with session_scope() as session:
        sid = uuid.uuid4()
        await session.execute(
            ChatSession.__table__.insert().values(
                session_id=sid,
                user_id=None,
                created_at=func.now(),
                last_active_at=func.now(),
                expires_at=func.now() + text("interval '7 days'"),
            )
        )
        return sid


async def _session_row(sid):
    from app.db.models import ChatSession
    from app.db.session import session_scope
    async with session_scope() as session:
        row = (
            await session.execute(
                select(ChatSession.user_id, ChatSession.expires_at).where(
                    ChatSession.session_id == sid
                )
            )
        ).first()
        return (row[0], row[1]) if row else None


async def _expire_session(sid):
    from app.db.models import ChatSession
    from app.db.session import session_scope
    async with session_scope() as session:
        await session.execute(
            update(ChatSession)
            .where(ChatSession.session_id == sid)
            .values(expires_at=func.now() - text("interval '1 minute'"))
        )


async def _fetch_messages(session_id):
    from app.db.models import Message
    from app.db.session import session_scope
    async with session_scope() as session:
        rows = (
            await session.execute(
                select(Message).where(Message.session_id == session_id).order_by(Message.id)
            )
        ).scalars()
        return [(row.role, row.content) for row in rows]


async def _mentor_state(mentor_id):
    from app.db.models import Mentor, ReviewRecord
    from app.db.session import session_scope
    async with session_scope() as session:
        item = (
            await session.execute(select(Mentor.__table__).where(Mentor.id == mentor_id))
        ).mappings().first()
        records = (
            await session.execute(
                select(func.count()).select_from(ReviewRecord).where(
                    ReviewRecord.mentor_id == mentor_id
                )
            )
        ).scalar()
        return (dict(item) if item else None), int(records)


def db_call(client, fn, *args):
    return client.portal.call(fn, *args)


def me_id(client):
    return client.get("/api/auth/me").json()["data"]["user"]["id"]


def login_as(client, prefix):
    email = f"{prefix}-{uuid4().hex[:10]}@stu.pku.edu.cn"
    login_user(client, email)
    return me_id(client)


def post_chat(client, message, session_id=None, headers=ORIGIN_HEADERS):
    payload = {"message": message}
    if session_id is not None:
        payload["session_id"] = session_id
    return client.post("/api/chat", json=payload, headers=headers)


# --------------------------------------------------------------------------- A4 对话隔离


def test_chat_requires_login_and_401_precedes_origin(client, auth_env):
    """未登录 + 合法参数 → 401；即使不带 Origin 也先认证。"""
    for headers in (ORIGIN_HEADERS, None):
        r = client.post("/api/chat", json={"message": "你好"}, headers=headers)
        assert r.status_code == 401
        assert r.json()["message"] == "登录已失效，请重新登录"


def test_chat_new_session_binds_current_user(client, auth_env):
    """新对话必须写入当前用户 ID（契约 A.4.2）。"""
    uid = login_as(client, "a4")
    data = post_chat(client, "你好").json()["data"]
    owner, _ = db_call(client, _session_row, uuid.UUID(data["session_id"]))
    assert owner is not None and str(owner) == uid
    client.post("/api/auth/logout", headers=ORIGIN_HEADERS)


def test_chat_foreign_session_403_without_side_effects(client, auth_env):
    """双账号交叉访问：他人 403；不读历史、不续期、不追加消息。"""
    login_as(client, "a4-a")
    sid = uuid.UUID(post_chat(client, "第一轮").json()["data"]["session_id"])
    rows_before = db_call(client, _fetch_messages, sid)
    state_before = db_call(client, _session_row, sid)

    logout_user(client)
    login_as(client, "a4-b")
    r = post_chat(client, "第二轮", session_id=str(sid))

    assert r.status_code == 403
    assert r.json()["message"] == "无权访问该对话"
    assert db_call(client, _session_row, sid) == state_before      # 未续期
    assert db_call(client, _fetch_messages, sid) == rows_before    # 未追加


def test_chat_anonymous_session_403(client, auth_env):
    """旧匿名会话（user_id=NULL）不可认领：403 而非自动归属。"""
    login_as(client, "a4-anon")
    sid = db_call(client, _insert_anonymous_session)
    r = post_chat(client, "你好", session_id=str(sid))
    assert r.status_code == 403
    state = db_call(client, _session_row, sid)
    assert state is not None and state[0] is None    # 未被写入当前用户


def test_chat_foreign_expired_still_403(client, auth_env):
    """他人记录即使已过期也先返回 403（先归属、再有效期）。"""
    login_as(client, "a4-exp-a")
    sid = uuid.UUID(post_chat(client, "第一轮").json()["data"]["session_id"])
    logout_user(client)
    login_as(client, "a4-exp-b")
    db_call(client, _expire_session, sid)
    r = post_chat(client, "第二轮", session_id=str(sid))
    assert r.status_code == 403
    assert r.json()["code"] == 403


def test_chat_requires_trusted_origin_403(client, auth_env):
    """已登录但 Origin 缺失/伪造 → 403。"""
    login_as(client, "a4-origin")
    for headers in (None, {"Origin": "http://evil.example"}):
        r = post_chat(client, "你好", headers=headers)
        assert r.status_code == 403
        assert r.json()["message"] == "请求来源不受信任"


# --------------------------------------------------------------------------- A5 提交者与审计


def test_submit_requires_login(client, auth_env):
    r = client.post(
        "/api/mentors",
        json={"name": "游客提交", "title": "教授", "college": "信息学院",
              "research_directions": ["人工智能"]},
        headers=ORIGIN_HEADERS,
    )
    assert r.status_code == 401


def test_submit_records_server_identity_and_ignores_forged_fields(client, auth_env):
    """提交者与提交审计均写服务端身份；伪造 created_by/role/status 无效。"""
    uid = login_as(client, "a5")
    r = client.post(
        "/api/mentors",
        json={
            "name": "虚构身份审计导师", "title": "教授", "college": "信息学院",
            "research_directions": ["人工智能"],
            "created_by": "admin", "role": "admin", "status": "approved",
            "reviewer": "admin", "user_id": "00000000-0000-0000-0000-000000000000",
        },
        headers=ORIGIN_HEADERS,
    )
    assert r.status_code == 201, r.text
    item_id = r.json()["data"]["id"]
    expected = f"user:{uid}"
    state, records = db_call(client, _mentor_state, item_id)
    assert state["created_by"] == expected
    assert records == 1
    db_row = db_call(client, _mentor_state, item_id)[0]
    assert db_row["status"] == "pending"          # status 不能被客户端指定
    # 清理：驳回后不进入公开列表
    logout_user(client)
    login_user(client, f"a5-admin-{uuid4().hex[:10]}@stu.pku.edu.cn")
    client.post(f"/api/review/{item_id}/reject",
                json={"reason": "身份审计测试结束"},
                headers=ADMIN_HEADERS | {"X-Admin-Token": ADMIN_TOKEN_TEST})


def test_public_output_does_not_leak_email(client, auth_env, monkeypatch):
    """公开列表/详情/审核详情不出现邮箱或邮箱派生显示名。"""
    monkeypatch.setattr(settings, 'ADMIN_TOKEN', ADMIN_TOKEN_TEST)
    login_as(client, "a5-pub")
    r = client.post(
        "/api/mentors",
        json={"name": "虚构公开输出导师", "title": "教授", "college": "隐私学院",
              "research_directions": ["人工智能"]},
        headers=ORIGIN_HEADERS,
    )
    item_id = r.json()["data"]["id"]
    logout_user(client)
    login_user(client, f"a5-pub-admin-{uuid4().hex[:10]}@stu.pku.edu.cn")
    admin_headers = ADMIN_HEADERS | {"X-Admin-Token": ADMIN_TOKEN_TEST}
    approve = client.post(f"/api/review/{item_id}/approve", headers=admin_headers)
    assert approve.status_code == 200, approve.text

    listed = client.get("/api/mentors", params={"college": "隐私学院"}).json()["data"]
    detail = client.get(f"/api/mentors/{item_id}").json()["data"]
    audit = client.get(f"/api/review/{item_id}", headers=admin_headers).json()["data"]
    for payload in (listed, detail, audit):
        blob = str(payload)
        assert "@stu.pku.edu.cn" not in blob and "@pku.edu.cn" not in blob
        assert "北大用户" not in blob
    assert detail["created_by"].startswith("user:")
    for record in audit["review_records"]:
        assert record["reviewer"].startswith("user:")
    client.post(f"/api/review/{item_id}/withdraw",
                json={"reason": "公开输出测试结束"}, headers=admin_headers)


# --------------------------------------------------------------------------- A6 审核权限


def test_review_matrix_all_routes(client, auth_env, monkeypatch):
    """全部审核路由 × 游客(+凭证)/普通用户/双凭证（契约 §4 矩阵）。"""
    monkeypatch.setattr(settings, 'ADMIN_TOKEN', ADMIN_TOKEN_TEST)

    def call(path, headers):
        if path in ('/pending', '/1'):
            return client.get('/api/review' + path, headers=headers)
        return client.post('/api/review' + path, json={'reason': 'x'}, headers=headers)

    for token in (None, ADMIN_TOKEN_TEST):
        headers = ORIGIN_HEADERS | {'X-Admin-Token': token} if token else ORIGIN_HEADERS
        for path in REVIEW_ROUTES:
            assert call(path, headers).status_code == 401
    login_as(client, "a6-user")
    for path in REVIEW_ROUTES:
        assert call(path, ORIGIN_HEADERS).status_code == 403
    for path in REVIEW_ROUTES:
        assert call(path, ADMIN_HEADERS).status_code in (200, 404, 409)


def test_review_no_anonymous_bypass(client, auth_env, monkeypatch):
    """旧开关任何取值都执行双凭证；客户端 role 自授无效。"""
    monkeypatch.setattr(settings, 'ADMIN_TOKEN', ADMIN_TOKEN_TEST)
    for enabled in (False, True):
        monkeypatch.setattr(settings, 'REVIEW_AUTH_ENABLED', enabled)
        r = client.post("/api/review/1/approve",
                        json={"role": "admin", "reviewer": "admin"},
                        headers=ORIGIN_HEADERS)
        assert r.status_code == 401


def test_review_self_operations_403_before_idempotent(client, auth_env, monkeypatch):
    """本人四种操作全 403，且先于幂等状态返回；无状态/审计/索引副作用。"""
    monkeypatch.setattr(settings, 'ADMIN_TOKEN', ADMIN_TOKEN_TEST)
    uid = login_as(client, "a6-self")
    item_id = client.post(
        "/api/mentors",
        json={"name": "虚构本人审核导师", "title": "教授", "college": "信息学院",
              "research_directions": ["人工智能"]},
        headers=ORIGIN_HEADERS,
    ).json()["data"]["id"]
    self_headers = ORIGIN_HEADERS | {"X-Admin-Token": ADMIN_TOKEN_TEST}

    state0, records0 = db_call(client, _mentor_state, item_id)
    assert state0["created_by"] == f"user:{uid}"
    for verb in ("approve", "reject", "withdraw", "restore"):
        r = client.post(f"/api/review/{item_id}/{verb}",
                        json={"reason": "本人操作"}, headers=self_headers)
        assert r.status_code == 403, r.text
        assert r.json()["message"] == "不能审核本人提交的资料"
    state1, records1 = db_call(client, _mentor_state, item_id)
    assert (state1["status"], state1["embedding_status"], records1) == (
        state0["status"], state0["embedding_status"], records0
    )


def test_review_self_reject_precedes_idempotent_return(client, auth_env, monkeypatch):
    """条目已处于目标状态时，本人重复操作仍 403（不能借幂等绕过）。"""
    monkeypatch.setattr(settings, 'ADMIN_TOKEN', ADMIN_TOKEN_TEST)
    sub_email = f"a6-idem-sub-{uuid4().hex[:10]}@stu.pku.edu.cn"
    login_user(client, sub_email)
    item_id = client.post(
        "/api/mentors",
        json={"name": "虚构幂等本人导师", "title": "教授", "college": "信息学院",
              "research_directions": ["人工智能"]},
        headers=ORIGIN_HEADERS,
    ).json()["data"]["id"]
    logout_user(client)
    login_as(client, "a6-idem-admin")
    admin_headers = ADMIN_HEADERS
    assert client.post(f"/api/review/{item_id}/reject",
                       json={"reason": "管理员驳回"}, headers=admin_headers).status_code == 200
    before = client.get(f"/api/review/{item_id}", headers=admin_headers).json()["data"]["review_records"]
    logout_user(client)
    login_user(client, sub_email)         # 原提交者回来，条目已处于 rejected（幂等目标态）
    self_headers = ORIGIN_HEADERS | {"X-Admin-Token": ADMIN_TOKEN_TEST}
    r = client.post(f"/api/review/{item_id}/reject",
                    json={"reason": "本人重复驳回"}, headers=self_headers)
    assert r.status_code == 403           # 本人限制先于幂等返回
    assert r.json()["message"] == "不能审核本人提交的资料"
    after = client.get(f"/api/review/{item_id}", headers=admin_headers).json()["data"]["review_records"]
    assert after == before


def test_review_rejection_has_no_side_effects(client, auth_env, monkeypatch):
    """401/403 拒绝路径不变更状态、不写审计、不触发索引。"""
    monkeypatch.setattr(settings, 'ADMIN_TOKEN', ADMIN_TOKEN_TEST)
    login_as(client, "a6-side-sub")
    item_id = client.post(
        "/api/mentors",
        json={"name": "虚构副作用导师", "title": "教授", "college": "信息学院",
              "research_directions": ["人工智能"]},
        headers=ORIGIN_HEADERS,
    ).json()["data"]["id"]
    state0, records0 = db_call(client, _mentor_state, item_id)
    # 游客 + 正确凭证 → 401（先退出提交者登录态）
    logout_user(client)
    r1 = client.post(f"/api/review/{item_id}/approve",
                     headers=ORIGIN_HEADERS | {"X-Admin-Token": ADMIN_TOKEN_TEST})
    assert r1.status_code == 401
    # 普通用户（非本人）→ 403
    logout_user(client)
    login_as(client, "a6-side-user")
    r2 = client.post(f"/api/review/{item_id}/approve", headers=ORIGIN_HEADERS)
    assert r2.status_code == 403
    state1, records1 = db_call(client, _mentor_state, item_id)
    assert (state1["status"], state1["embedding_status"], records1) == (
        state0["status"], state0["embedding_status"], records0
    )
