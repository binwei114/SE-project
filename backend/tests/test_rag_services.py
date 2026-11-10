"""RAG 服务单元测试（不依赖数据库与外部 API，全部走 monkeypatch/mock）。

覆盖：

- `llm.parse_json_payload`：围栏 / 思考标签 / 前后缀文字 / 畸形输入；
- `query_rewriter.summarize`：未配置降级、LLM 正常、LLM 输出不合法降级、历史进入 prompt；
- `reranker.rerank`：未配置降级（距离排序 + 模板理由）、LLM 正常、编造 id 丢弃、
  输出 `[]`（均不相关，非降级）、top_k 截断；
- `retriever.KeywordRetriever.retrieve_scored`：关键词打分与排序；
- `chat._run_rag`：全降级链路（关键词检索 → 模板理由 → Mock 生成）、无结果链路、
  非 approved 条目不可引用、references 形状（url/reason/snippet）、LLM 重排链路。

真实向量/真实 LLM 链路的验证走 `scripts/verify_embedding.py` 与接口联调，不在本文件。
"""

from __future__ import annotations

import asyncio

import pytest

from app.core.config import settings
from app.models.mentor import Mentor
from app.routers.chat import _build_snippet, _pick_reference_field, _run_rag
from app.services import llm as llm_module
from app.services.conversation import ContextMessage
from app.services.embedding import reset_embedding_provider
from app.services.llm import LLMError, parse_json_payload
from app.services.query_rewriter import summarize
from app.services.reranker import Candidate, rerank
from app.services.retriever import KeywordRetriever
from app.data.seed_data import SEED_MENTORS


@pytest.fixture(autouse=True)
def _isolate_providers():
    """每个用例前后清空 embedding provider 单例，避免配置串扰。"""
    reset_embedding_provider()
    yield
    reset_embedding_provider()


def _clear_llm(monkeypatch):
    monkeypatch.setattr(settings, "LLM_API_KEY", "")
    monkeypatch.setattr(settings, "LLM_API_BASE", "")
    monkeypatch.setattr(settings, "LLM_MODEL", "")


def _config_llm(monkeypatch):
    monkeypatch.setattr(settings, "LLM_API_KEY", "test-key")
    monkeypatch.setattr(settings, "LLM_API_BASE", "https://example.com/v1")
    monkeypatch.setattr(settings, "LLM_MODEL", "test-model")


def _mentor(mid, name, **kw):
    kw.setdefault("major", "")
    return Mentor(id=mid, name=name, title="教授", college="计算机学院", **kw)


def _arch_candidates():
    m12 = _mentor(
        12, "秦朗",
        research_directions=["计算机体系结构与工程"],
        tags=["体系结构", "硬件加速"],
        description="研究面向大模型推理的硬件加速结构",
        topics=["存算一体加速器结构"],
    )
    m13 = _mentor(
        13, "季远",
        research_directions=["计算机体系结构与工程", "操作系统与网络"],
        tags=["体系结构", "并行计算"],
        description="研究多核与众核处理器的体系结构",
        topics=["缓存一致性协议"],
    )
    return [
        Candidate(mentor_id=12, mentor=m12, distance=0.42),
        Candidate(mentor_id=13, mentor=m13, distance=0.15),
    ]


# --------------------------------------------------------------------------- parse_json_payload


def test_parse_plain_object():
    assert parse_json_payload('{"a": 1}') == {"a": 1}


def test_parse_fenced_json():
    assert parse_json_payload('```json\n{"a": 1}\n```') == {"a": 1}


def test_parse_with_prefix_suffix_text():
    assert parse_json_payload('好的，结果是 {"a": 1} 请查收') == {"a": 1}


def test_parse_with_think_tag():
    assert parse_json_payload('<think>推理过程</think>\n{"a": 1}') == {"a": 1}


def test_parse_array():
    assert parse_json_payload('[{"mentor_id": 1}, {"mentor_id": 2}]') == [
        {"mentor_id": 1},
        {"mentor_id": 2},
    ]


def test_parse_brace_inside_string():
    assert parse_json_payload('{"reason": "含 } 花括号"}') == {"reason": "含 } 花括号"}


def test_parse_no_json_raises():
    with pytest.raises(LLMError):
        parse_json_payload("完全没有任何 JSON 结构")


def test_parse_unclosed_json_raises():
    with pytest.raises(LLMError):
        parse_json_payload('{"a": 1')


def test_chat_completion_payload_uses_configured_limits(monkeypatch):
    import json

    import httpx

    captured = {}

    def handler(request):
        captured.update(json.loads(request.content))
        return httpx.Response(
            200, json={"choices": [{"message": {"content": "ok"}}]}
        )

    async def run():
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        monkeypatch.setattr(llm_module, "_client", client)
        monkeypatch.setattr(settings, "LLM_API_KEY", "test")
        monkeypatch.setattr(settings, "LLM_API_BASE", "http://test")
        monkeypatch.setattr(settings, "LLM_MODEL", "test-model")
        monkeypatch.setattr(settings, "LLM_MAX_TOKENS", 2048)
        monkeypatch.setattr(settings, "LLM_REASONING_EFFORT", "none")
        try:
            return await llm_module.chat_completion(
                [{"role": "user", "content": "hi"}]
            )
        finally:
            await client.aclose()

    assert asyncio.run(run()) == "ok"
    assert captured["max_tokens"] == 2048
    assert captured["reasoning_effort"] == "none"


# --------------------------------------------------------------------------- query_rewriter


def test_rewrite_not_configured_degrades_to_message(monkeypatch):
    _clear_llm(monkeypatch)
    result = asyncio.run(summarize([], "我想做体系结构方向的研究"))
    assert result.degraded is True
    assert result.search_query == "我想做体系结构方向的研究"


def test_rewrite_llm_ok(monkeypatch):
    _config_llm(monkeypatch)

    async def fake_chat(messages, **kwargs):
        return (
            '{"intent_summary": "体系结构方向", '
            '"constraints": ["硬件加速"], '
            '"search_query": "计算机体系结构 硬件加速"}'
        )

    monkeypatch.setattr(llm_module, "chat_completion", fake_chat)
    result = asyncio.run(summarize([], "我想做体系结构方向的研究"))
    assert result.degraded is False
    assert result.search_query == "计算机体系结构 硬件加速"
    assert result.intent_summary == "体系结构方向"
    assert result.constraints == ("硬件加速",)


def test_rewrite_llm_invalid_json_degrades(monkeypatch):
    _config_llm(monkeypatch)

    async def fake_chat(messages, **kwargs):
        return "抱歉我不知道怎么输出 JSON"

    monkeypatch.setattr(llm_module, "chat_completion", fake_chat)
    result = asyncio.run(summarize([], "原问题"))
    assert result.degraded is True
    assert result.search_query == "原问题"


def test_rewrite_llm_raises_degrades(monkeypatch):
    _config_llm(monkeypatch)

    async def fake_chat(messages, **kwargs):
        raise LLMError("网络超时")

    monkeypatch.setattr(llm_module, "chat_completion", fake_chat)
    result = asyncio.run(summarize([], "原问题"))
    assert result.degraded is True
    assert result.search_query == "原问题"


def test_rewrite_prompt_contains_history_and_citations(monkeypatch):
    _config_llm(monkeypatch)
    captured = {}

    async def fake_chat(messages, **kwargs):
        captured["content"] = messages[-1]["content"]
        return '{"intent_summary": "s", "constraints": [], "search_query": "体系结构 本科生"}'

    monkeypatch.setattr(llm_module, "chat_completion", fake_chat)
    context = [
        ContextMessage(role="user", content="我想做体系结构方向的研究"),
        ContextMessage(
            role="assistant",
            content="知识库中体系结构方向有秦朗老师……",
            citations=[{"mentor_id": 12, "mentor_name": "秦朗"}],
        ),
    ]
    asyncio.run(summarize(context, "他的课题是什么？"))
    content = captured["content"]
    assert "我想做体系结构方向的研究" in content
    assert "秦朗" in content          # 历史引用进入上下文（兴趣累积）
    assert "他的课题是什么？" in content  # 当前问题进入上下文


# --------------------------------------------------------------------------- reranker


def test_rerank_not_configured_falls_back_to_distance(monkeypatch):
    _clear_llm(monkeypatch)
    picks, degraded = asyncio.run(rerank("体系结构", _arch_candidates(), top_k=3))
    assert degraded is True
    assert [p.mentor_id for p in picks] == [13, 12]   # 余弦距离升序
    assert all(p.reason for p in picks)               # 模板理由非空


def test_rerank_llm_ok(monkeypatch):
    _config_llm(monkeypatch)

    async def fake_chat(messages, **kwargs):
        return (
            '[{"mentor_id": 12, "reason": "研究方向为计算机体系结构与工程", '
            '"matched_fields": ["research_directions"]}]'
        )

    monkeypatch.setattr(llm_module, "chat_completion", fake_chat)
    picks, degraded = asyncio.run(rerank("体系结构", _arch_candidates(), top_k=3))
    assert degraded is False
    assert [p.mentor_id for p in picks] == [12]
    assert picks[0].matched_fields == ("research_directions",)
    assert "计算机体系结构与工程" in picks[0].reason


def test_rerank_drops_fabricated_mentor_id(monkeypatch):
    _config_llm(monkeypatch)

    async def fake_chat(messages, **kwargs):
        return (
            '[{"mentor_id": 999, "reason": "编造的导师", "matched_fields": []}, '
            '{"mentor_id": 12, "reason": "研究方向为计算机体系结构与工程", '
            '"matched_fields": ["research_directions"]}]'
        )

    monkeypatch.setattr(llm_module, "chat_completion", fake_chat)
    picks, degraded = asyncio.run(rerank("体系结构", _arch_candidates(), top_k=3))
    assert degraded is False
    assert [p.mentor_id for p in picks] == [12]       # 编造的 999 被丢弃


def test_rerank_all_fabricated_falls_back(monkeypatch):
    _config_llm(monkeypatch)

    async def fake_chat(messages, **kwargs):
        return '[{"mentor_id": 999, "reason": "编造", "matched_fields": []}]'

    monkeypatch.setattr(llm_module, "chat_completion", fake_chat)
    picks, degraded = asyncio.run(rerank("体系结构", _arch_candidates(), top_k=3))
    assert degraded is True                           # 输出全无效 → 不信任，降级
    assert [p.mentor_id for p in picks] == [13, 12]


def test_rerank_empty_array_means_no_relevant(monkeypatch):
    _config_llm(monkeypatch)

    async def fake_chat(messages, **kwargs):
        return "[]"

    monkeypatch.setattr(llm_module, "chat_completion", fake_chat)
    picks, degraded = asyncio.run(rerank("食堂菜单", _arch_candidates(), top_k=3))
    assert picks == []
    assert degraded is False                          # 均不相关是合法输出，非降级


def test_rerank_truncates_to_top_k(monkeypatch):
    _config_llm(monkeypatch)

    async def fake_chat(messages, **kwargs):
        return (
            '[{"mentor_id": 12, "reason": "a", "matched_fields": []}, '
            '{"mentor_id": 13, "reason": "b", "matched_fields": []}]'
        )

    monkeypatch.setattr(llm_module, "chat_completion", fake_chat)
    picks, degraded = asyncio.run(rerank("体系结构", _arch_candidates(), top_k=1))
    assert degraded is False
    assert [p.mentor_id for p in picks] == [12]       # 按 LLM 顺序截断


def test_rerank_empty_candidates_short_circuits(monkeypatch):
    _clear_llm(monkeypatch)
    picks, degraded = asyncio.run(rerank("任意", [], top_k=3))
    assert picks == []
    assert degraded is False


# --------------------------------------------------------------------------- 关键词检索打分


def test_retrieve_scored_orders_by_hits():
    retriever = KeywordRetriever(SEED_MENTORS)
    scored = retriever.retrieve_scored("体系结构 人工智能", top_k=6)
    assert scored, "种子数据中应能命中体系结构/人工智能"
    scores = [score for _, score in scored]
    assert all(score > 0 for score in scores)
    assert scores == sorted(scores, reverse=True)     # 命中数降序
    ids = {mentor.id for mentor, _ in scored}
    assert {12, 13} <= ids                            # 体系结构标签命中


# --------------------------------------------------------------------------- references 组装


def test_pick_reference_field_prefers_matched_then_fallback():
    mentor = _mentor(1, "温予", research_directions=["生物系统与计算生物学"])
    # matched 里的 tags 在条目上为空 → 回退到 research_directions
    assert _pick_reference_field(mentor, ("tags",)) == "research_directions"
    assert _pick_reference_field(mentor, ("research_directions",)) == "research_directions"


def test_build_snippet_from_directions():
    mentor = _mentor(1, "温予", research_directions=["生物系统与计算生物学"])
    assert _build_snippet(mentor, "research_directions") == "研究方向：生物系统与计算生物学"


def test_build_snippet_truncated_to_200():
    mentor = _mentor(1, "温予", description="长" * 300)
    snippet = _build_snippet(mentor, "description")
    assert len(snippet) <= 200
    assert snippet.startswith("简介：")


def test_build_snippet_from_papers_titles():
    from app.models.mentor import Paper

    mentor = _mentor(
        1, "温予",
        research_directions=["方向"],
        papers=[Paper(title="论文甲", url="https://example.com/p/1")],
    )
    assert _build_snippet(mentor, "papers") == "论文：论文甲"


# --------------------------------------------------------------------------- _run_rag 全管线


class _FakeResult:
    def __init__(self, items):
        self._items = items

    def scalars(self):
        return self

    def all(self):
        return self._items


class _FakeSession:
    """只满足 `_keyword_candidates` 的 `session.execute(select(...))`。"""

    def __init__(self, mentors):
        self._mentors = mentors

    async def execute(self, _stmt):
        return _FakeResult(self._mentors)


def _fake_mentors():
    return [
        _mentor(
            12, "秦朗",
            research_directions=["计算机体系结构与工程"],
            tags=["体系结构", "硬件加速"],
            description="研究面向大模型推理的硬件加速结构",
            topics=["存算一体加速器结构"],
        ),
        _mentor(
            13, "季远",
            research_directions=["计算机体系结构与工程"],
            tags=["体系结构", "并行计算"],
            description="研究多核与众核处理器的体系结构",
            topics=["缓存一致性协议"],
        ),
        _mentor(
            99, "待审导师",
            research_directions=["计算机体系结构与工程"],
            tags=["体系结构"],
            description="状态不是 approved 的条目",
            topics=[],
            status="pending",
        ),
        _mentor(
            1, "温予",
            research_directions=["生物系统与计算生物学"],
            tags=["医学成像"],
            description="研究医学影像的计算分析方法",
            topics=["医学影像的表示学习"],
        ),
    ]


def _run(message, context=None):
    return asyncio.run(_run_rag(_FakeSession(_fake_mentors()), context or [], message))


def test_run_rag_full_degraded_chain(monkeypatch):
    """无 LLM / 无 embedding：关键词检索 → 模板理由 → Mock 生成，结构不变。"""
    _clear_llm(monkeypatch)
    monkeypatch.setattr(settings, "EMBEDDING_PROVIDER", "none")
    reply, references, no_info, degraded = _run("我想做体系结构方向的研究")

    assert no_info is False
    assert [ref.mentor_id for ref in references] == [12, 13]  # pending 99 被复核剔除
    assert degraded == ["rewrite", "vector", "rerank", "generate"]
    assert reply.startswith("针对您的问题")
    for ref in references:
        assert ref.url == f"/mentors/{ref.mentor_id}"
        assert ref.reason
        assert ref.snippet and len(ref.snippet) <= 200
        assert ref.field in ("research_directions", "topics", "description", "tags", "papers")
        assert ref.mentor_name in {"秦朗", "季远"}


def test_run_rag_no_result_returns_frozen_reply(monkeypatch):
    _clear_llm(monkeypatch)
    monkeypatch.setattr(settings, "EMBEDDING_PROVIDER", "none")
    reply, references, no_info, degraded = _run("食堂晚饭吃什么")

    assert reply == "知识库中暂无相关信息"
    assert references == []
    assert no_info is True
    assert "rerank" not in degraded   # 候选为空跳过重排（§5：非重排降级）
    assert "rewrite" in degraded and "vector" in degraded


def test_run_rag_non_approved_never_referenced(monkeypatch):
    _clear_llm(monkeypatch)
    monkeypatch.setattr(settings, "EMBEDDING_PROVIDER", "none")
    _, references, _, _ = _run("体系结构")
    assert 99 not in [ref.mentor_id for ref in references]


def test_run_rag_llm_rewrite_and_rerank(monkeypatch):
    """LLM 可用：总结与重排走真实调用路径（mock 网络），生成走 stub。"""
    _config_llm(monkeypatch)
    monkeypatch.setattr(settings, "EMBEDDING_PROVIDER", "none")

    async def fake_chat(messages, **kwargs):
        content = messages[-1]["content"]
        if "候选条目" in content:
            return (
                '[{"mentor_id": 13, "reason": "研究方向为计算机体系结构与工程", '
                '"matched_fields": ["research_directions"]}]'
            )
        return (
            '{"intent_summary": "体系结构方向", "constraints": [], '
            '"search_query": "计算机体系结构 硬件加速"}'
        )

    monkeypatch.setattr(llm_module, "chat_completion", fake_chat)

    class _StubGenerator:
        def __init__(self, *_args, **_kwargs):
            pass

        def generate(self, query, references):
            return f"LLM 回答（{len(references)} 条出处）"

    monkeypatch.setattr("app.routers.chat.LLMGenerator", _StubGenerator)

    reply, references, no_info, degraded = _run("我想做体系结构方向的研究")
    assert no_info is False
    assert [ref.mentor_id for ref in references] == [13]
    assert "rewrite" not in degraded
    assert "rerank" not in degraded
    assert "generate" not in degraded
    assert reply == "LLM 回答（1 条出处）"
