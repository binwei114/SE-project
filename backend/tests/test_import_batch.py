"""Offline validation and PostgreSQL acceptance tests for controlled imports."""

import json
from functools import partial
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import delete, select, update

from app.core.config import settings
from app.data.seed_data import SEED_MENTORS
from app.db import import_batch as batch
from app.db.models import Mentor, MentorEmbedding, ReviewRecord
from app.db.seed import seed_row
from app.db.session import session_scope
from app.services.embedding import EmbeddingError, get_embedding_provider, reset_embedding_provider
from app.services.indexer import build_for_mentor
from conftest import ADMIN_HEADERS, ADMIN_TOKEN_TEST, ORIGIN_HEADERS, login_user


def item(key="first", **fields):
    return {
        "person_key": f"test/{key}",
        "sample_ids": [f"test/{key}"],
        "name": f"虚构导师 {key}",
        "title": "教授",
        "college": "测试学院",
        "major": "计算机科学",
        "research_directions": ["人工智能"],
        "topics": [key],
        "description": "研究检索增强生成",
        "homepage_url": f"https://example.test/people/{key}",
        "papers": [{"title": "Research paper", "url": f"https://example.test/papers/{key}"}],
        "tags": ["检索"],
        "source_url": f"https://example.test/sources/{key}",
        "provenance": {},
        **fields,
    }


def manifest(batch_id, *items):
    return {"schema_version": 1, "batch_id": batch_id, "items": list(items), "excluded": []}


def test_validate_manifest_item_normalizes_a_clean_row():
    submission = batch.validate_manifest_item(item(
        title=" 教授 ", homepage_url="https://example.test", source_url="https://example.test"
    ))
    assert submission.title == "教授"
    assert str(submission.source_url) == str(submission.homepage_url) == "https://example.test/"
    assert str(submission.papers[0].url) == "https://example.test/papers/first"


@pytest.mark.parametrize(
    ("change", "detail"),
    [
        ({"title": " "}, "title"),
        ({"research_directions": ["未收录方向"]}, "research_directions"),
        ({"source_url": None}, "source_url"),
        ({"source_url": "ftp://example.test"}, "source_url"),
        ({"papers": [{"title": "Paper", "url": "bad-url"}]}, "papers.0.url"),
        ({"homepage_url": "bad-url"}, "homepage_url"),
        ({"person_key": " "}, "person_key"),
        ({"description": "embedded\x00NUL"}, "NUL"),
    ],
)
def test_validate_manifest_item_rejects_invalid_rows(change, detail):
    with pytest.raises((ValueError, HTTPException)) as error:
        batch.validate_manifest_item(item(**change))
    assert detail in str(error.value)


def test_validate_manifest_item_requires_a_source_url():
    row = item()
    del row["source_url"]
    with pytest.raises(ValueError, match="source_url"):
        batch.validate_manifest_item(row)


def test_tracked_p4_l1_manifest_passes_offline_validation(capsys):
    manifest_path = Path(__file__).resolve().parents[1] / "data" / "batches" / "p4-l1-20261125" / "manifest.json"
    assert manifest_path.is_file(), f"missing tracked manifest: {manifest_path}"
    rc = batch.main(["import", "--manifest", str(manifest_path), "--dry-run", "--offline"])
    assert rc == 0
    report = json.loads(capsys.readouterr().out)
    assert report["batch_id"] == "p4-l1-20261125"
    assert report["counts"]["manifest_items"] == 476
    assert report["counts"]["inserted"] == 476
    assert report["counts"]["invalid_rows"] == 0
    assert report["failures"] == []


def test_offline_cli_writes_reconciliation_ledger(tmp_path, monkeypatch, capsys):
    def unexpected_call(*args, **kwargs):
        pytest.fail("offline validation must not access the database or embedding provider")

    monkeypatch.setattr(batch, "session_scope", unexpected_call)
    monkeypatch.setattr(batch, "get_embedding_provider", unexpected_call)
    monkeypatch.setattr(batch, "dispose_engine", unexpected_call)
    monkeypatch.setattr(settings, "DATABASE_URL", "postgresql+asyncpg://tester:example@db.test/test")
    path, ledger_out = tmp_path / "manifest.json", tmp_path / "result.json"
    path.write_text(json.dumps(manifest(
        "original",
        item("one", source_url="https://example.test"),
        item("two", source_url="https://example.test/"),
        item("three", person_key="test/one"),
        item("four", title=""),
        None,
        item("five"),
    )), encoding="utf-8")

    assert batch.main([
        "import", "--manifest", str(path), "--batch-id", "override-01",
        "--dry-run", "--offline", "--withdraw-seed", "--ledger-out", str(ledger_out),
    ]) == 0
    report = json.loads(ledger_out.read_text(encoding="utf-8"))
    assert report == json.loads(capsys.readouterr().out)
    assert report["batch_id"] == "override-01"
    assert report["actor"] == "batch:override-01"
    assert report["mode"] == "approved"
    assert report["dry_run"] and report["offline"]
    assert report["database"] == "postgresql+asyncpg://tester:***@db.test/test"
    assert report["embedding_provider"] is report["embedding_model"] is None
    assert report["counts"] == {
        "manifest_items": 6, "inserted": 2, "updated": 0, "skipped_conflict": 0,
        "invalid_rows": 4, "seed_withdrawn": 0, "embedding_ready": 0,
        "embedding_failed": 0, "embedding_not_applicable": 2,
    }
    assert [(row["person_key"], row["mentor_id"], row["action"]) for row in report["succeeded"]] == [
        ("test/one", None, "inserted"), ("test/five", None, "inserted"),
    ]
    assert [row["reason"] for row in report["failures"]] == [
        "duplicate_source_url", "duplicate_person_key", "invalid_row", "invalid_row",
    ]
    assert all(row["detail"] for row in report["failures"])


@pytest.mark.parametrize(
    ("batch_id", "flags", "detail"),
    [
        ("invalid/id", ["--dry-run", "--offline"], "batch_id"),
        ("valid", ["--offline"], "--offline requires --dry-run"),
    ],
)
def test_offline_cli_rejects_invalid_options(tmp_path, capsys, batch_id, flags, detail):
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest(batch_id)))
    assert batch.main(["import", "--manifest", str(path), *flags]) == 1
    assert detail in capsys.readouterr().err


@pytest.fixture
def batch_env(client, auth_env, monkeypatch):
    monkeypatch.setattr(settings, "USE_SEED_DATA", False)
    monkeypatch.setattr(settings, "EMBEDDING_PROVIDER", "mock")
    monkeypatch.setattr(settings, "LLM_API_KEY", "")
    monkeypatch.setattr(settings, "ADMIN_TOKEN", ADMIN_TOKEN_TEST)
    reset_embedding_provider()
    prefix = f"import-test-{uuid4().hex}"
    try:
        yield prefix
    finally:
        reset_embedding_provider()
        client.portal.call(_delete_test_batches, prefix)


async def _delete_test_batches(prefix):
    async with session_scope() as session:
        await session.execute(delete(Mentor).where(Mentor.created_by.startswith(f"batch:{prefix}")))


@pytest.fixture
def demo_ids(client, batch_env):
    # Keep any pre-existing demo data outside this test's seed operations.
    saved_owner = f"{batch_env}:existing-seed"

    async def setup():
        async with session_scope() as session:
            await session.execute(
                update(Mentor).where(Mentor.created_by == "seed").values(created_by=saved_owner)
            )
            mentors = []
            for sample in SEED_MENTORS:
                values = seed_row(sample)
                del values["id"]
                mentors.append(Mentor(**values))
            session.add_all(mentors)
            await session.flush()
            for mentor in mentors:
                assert await build_for_mentor(session, mentor.id) == "ready"
            return [mentor.id for mentor in mentors]

    ids = client.portal.call(setup)
    try:
        yield ids
    finally:
        async def cleanup():
            async with session_scope() as session:
                await session.execute(delete(Mentor).where(Mentor.id.in_(ids)))
                await session.execute(
                    update(Mentor).where(Mentor.created_by == saved_owner).values(created_by="seed")
                )

        client.portal.call(cleanup)


async def _stored_rows(ids):
    async with session_scope() as session:
        mentors = list(await session.scalars(
            select(Mentor).where(Mentor.id.in_(ids)).order_by(Mentor.id)
        ))
        reviews = list(await session.scalars(
            select(ReviewRecord).where(ReviewRecord.mentor_id.in_(ids)).order_by(ReviewRecord.id)
        ))
        vectors = set(await session.scalars(
            select(MentorEmbedding.mentor_id).where(MentorEmbedding.mentor_id.in_(ids))
        ))
    return mentors, reviews, vectors


def _call(client, fn, *args, **kwargs):
    return client.portal.call(partial(fn, *args, **kwargs))


def _response_data(response):
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_approved_import_isolates_demo_and_rolls_back(client, batch_env, demo_ids, db_ops):
    token = batch_env.replace("-", "_")
    row = item(token, college=f"导入测试学院 {token}")
    dataset = manifest(batch_env, row)
    report = _call(client, batch.import_batch, dataset, withdraw_seed=True)
    assert report["embedding_provider"] == "mock"
    assert report["counts"]["inserted"] == report["counts"]["embedding_ready"] == 1
    assert report["counts"]["seed_withdrawn"] == len(demo_ids) == 13
    mentor_id = report["succeeded"][0]["mentor_id"]
    reports = client.portal.call(batch.batch_status)
    assert {"created_by_group": "seed", "status": "withdrawn", "embedding_status": "not_applicable",
            "count": 13} in reports["mentors"]
    assert {"created_by_group": f"batch:{batch_env}", "status": "approved", "embedding_status": "ready",
            "count": 1} in reports["mentors"]

    seeds, seed_reviews, seed_vectors = client.portal.call(_stored_rows, demo_ids)
    assert {seed.status for seed in seeds} == {"withdrawn"}
    assert [review.decision for review in seed_reviews] == ["withdraw"] * 13
    assert not seed_vectors
    for seed_id in demo_ids:
        assert client.get(f"/api/mentors/{seed_id}").status_code == 404

    filters = {"college": row["college"], "research_direction": "人工智能"}
    listed = _response_data(client.get("/api/mentors", params=filters))
    assert [mentor["id"] for mentor in listed["items"]] == [mentor_id]
    filters["research_direction"] = "安全"
    assert _response_data(client.get("/api/mentors", params=filters))["items"] == []
    public = _response_data(client.get(f"/api/mentors/{mentor_id}"))
    assert public["name"] == row["name"]
    assert public["source_url"] == row["source_url"]

    login_user(client, f"i-batch-{uuid4().hex[:10]}@stu.pku.edu.cn")
    chat = _response_data(client.post("/api/chat", json={"message": token}, headers=ORIGIN_HEADERS))
    try:
        reference = next(ref for ref in chat["references"] if ref["mentor_id"] == mentor_id)
        assert reference["url"] == f"/mentors/{mentor_id}"
        assert reference["snippet"]
    finally:
        db_ops.cleanup(client, chat["session_id"])

    review_url = f"/api/review/{mentor_id}"
    before = _response_data(client.get(review_url, headers=ADMIN_HEADERS))
    assert before["item"]["created_by"] == f"batch:{batch_env}"
    assert [(r["decision"], r["reviewer"]) for r in before["review_records"]] == [
        ("approve", f"batch:{batch_env}")
    ]

    rerun = _call(client, batch.import_batch, dataset, withdraw_seed=True)
    assert rerun["counts"]["inserted"] == rerun["counts"]["seed_withdrawn"] == 0
    assert rerun["counts"]["updated"] == rerun["counts"]["embedding_ready"] == 1
    assert rerun["succeeded"][0]["mentor_id"] == mentor_id
    after = _response_data(client.get(review_url, headers=ADMIN_HEADERS))
    assert after["review_records"] == before["review_records"]
    assert client.portal.call(batch.batch_status, batch_env)["mentors"] == [
        {"created_by_group": f"batch:{batch_env}", "status": "approved", "embedding_status": "ready", "count": 1}
    ]

    withdrawn = _response_data(client.post(
        f"{review_url}/withdraw", json={"reason": "测试下架"}, headers=ADMIN_HEADERS,
    ))
    assert withdrawn["status"] == "withdrawn"
    restored = _response_data(client.post(f"{review_url}/restore", headers=ADMIN_HEADERS))
    assert restored["status"] == "pending"
    approved = _response_data(client.post(f"{review_url}/approve", headers=ADMIN_HEADERS))
    assert approved["embedding_status"] == "ready"

    preview = _call(client, batch.rollback_batch, batch_env, restore_seed=True, dry_run=True)
    assert preview["counts"]["mentors_deleted"] == 1
    assert preview["counts"]["review_records_deleted"] == 4
    assert preview["counts"]["mentor_embeddings_deleted"] == 1
    assert preview["counts"]["seed_restored"] == 13
    assert client.get(f"/api/mentors/{mentor_id}").status_code == 200
    assert client.get(f"/api/mentors/{demo_ids[0]}").status_code == 404

    rolled_back = _call(client, batch.rollback_batch, batch_env, restore_seed=True)
    assert rolled_back["counts"]["embedding_ready"] == rolled_back["counts"]["seed_restored"] == 13
    assert client.portal.call(_stored_rows, [mentor_id]) == ([], [], set())
    seeds, seed_reviews, seed_vectors = client.portal.call(_stored_rows, demo_ids)
    assert {seed.status for seed in seeds} == {"approved"}
    assert {seed.embedding_status for seed in seeds} == {"ready"}
    assert seed_vectors == set(demo_ids)
    assert [
        (r.decision, r.previous_status, r.new_status)
        for r in seed_reviews if r.mentor_id == demo_ids[0]
    ] == [
        ("withdraw", "approved", "withdrawn"), ("restore", "withdrawn", "pending"),
        ("approve", "pending", "approved"),
    ]


def test_pending_import_accepts_valid_rows_and_reports_conflicts(client, batch_env):
    existing = item(f"{batch_env}-existing")
    original = _call(
        client, batch.import_batch, manifest(f"{batch_env}-other", existing), skip_embedding=True,
    )
    assert original["counts"]["embedding_not_applicable"] == 1
    original_id = original["succeeded"][0]["mentor_id"]
    valid = item(f"{batch_env}-valid")
    dataset = manifest(
        batch_env, valid, item("bad", title=""), item("conflict", source_url=existing["source_url"]),
    )

    preview = _call(client, batch.import_batch, dataset, mode="pending", dry_run=True)
    assert preview["counts"]["inserted"] == preview["counts"]["skipped_conflict"] == 1
    assert preview["succeeded"][0]["mentor_id"] is None
    assert client.portal.call(batch.batch_status, batch_env)["mentors"] == []

    report = _call(client, batch.import_batch, dataset, mode="pending")
    assert report["counts"]["inserted"] == 1
    assert report["counts"]["skipped_conflict"] == report["counts"]["invalid_rows"] == 1
    assert [failure["reason"] for failure in report["failures"]] == [
        "invalid_row", "conflict_existing_mentor",
    ]
    assert report["failures"][1]["existing_mentor_id"] == original_id
    mentor_id = report["succeeded"][0]["mentor_id"]
    assert client.get(f"/api/mentors/{mentor_id}").status_code == 404
    login_user(client, f"i-batch-{uuid4().hex[:10]}@stu.pku.edu.cn")
    pending_ids = []
    page = 1
    while mentor_id not in pending_ids:
        pending = _response_data(client.get(
            "/api/review/pending", params={"page": page, "page_size": 100}, headers=ADMIN_HEADERS
        ))
        pending_ids.extend(row["id"] for row in pending["items"])
        if not pending["items"] or len(pending_ids) >= pending["total"]:
            break
        page += 1
    assert mentor_id in pending_ids
    approved = _response_data(client.post(f"/api/review/{mentor_id}/approve", headers=ADMIN_HEADERS))
    assert approved["embedding_status"] == "ready"
    _, reviews, vectors = client.portal.call(_stored_rows, [mentor_id])
    assert [r.decision for r in reviews] == ["submit", "approve"]
    assert vectors == {mentor_id}

    # A changed source can match by name and college within the same batch.
    valid["source_url"] += "/revised"
    rerun = _call(client, batch.import_batch, manifest(batch_env, valid), mode="pending")
    assert rerun["counts"]["updated"] == 1
    assert rerun["succeeded"][0]["mentor_id"] == mentor_id
    mentors, reviews, vectors = client.portal.call(_stored_rows, [mentor_id])
    assert mentors[0].status == "pending"
    assert mentors[0].source_url == valid["source_url"]
    assert [(r.decision, r.previous_status, r.new_status) for r in reviews][-1] == (
        "submit", "approved", "pending",
    )
    assert not vectors


def test_failed_embedding_chunk_preserves_import_and_can_be_retried(client, batch_env, monkeypatch):
    monkeypatch.setattr(settings, "EMBEDDING_BATCH_SIZE", 1)
    rows = [item(f"{batch_env}-{n}", description=f"test chunk {n}") for n in (1, 2)]
    dataset = manifest(batch_env, *rows)
    provider = get_embedding_provider()
    embed = provider.embed_documents

    async def embed_or_fail(texts):
        assert len(texts) == 1
        if "test chunk 1" in texts[0]:
            raise EmbeddingError("controlled failure")
        return await embed(texts)

    monkeypatch.setattr(provider, "embed_documents", embed_or_fail)
    report = _call(client, batch.import_batch, dataset)
    assert report["counts"]["inserted"] == 2
    assert report["counts"]["embedding_failed"] == report["counts"]["embedding_ready"] == 1
    first_id, second_id = [row["mentor_id"] for row in report["succeeded"]]
    mentors, reviews, vectors = client.portal.call(_stored_rows, [first_id, second_id])
    assert [mentor.status for mentor in mentors] == ["approved", "approved"]
    assert [mentor.embedding_status for mentor in mentors] == ["failed", "ready"]
    assert [r.decision for r in reviews] == ["approve", "approve"]
    assert vectors == {second_id}

    retried = []

    async def record_embed(texts):
        retried.extend(texts)
        return await embed(texts)

    monkeypatch.setattr(provider, "embed_documents", record_embed)
    rerun = _call(client, batch.import_batch, dataset)
    assert rerun["counts"]["embedding_ready"] == 2
    assert len(retried) == 1 and "test chunk 1" in retried[0]

    retried.clear()
    rows[1]["description"] = "modified research description"
    changed = _call(client, batch.import_batch, dataset)
    assert changed["counts"]["updated"] == changed["counts"]["embedding_ready"] == 2
    assert len(retried) == 1 and rows[1]["description"] in retried[0]

    monkeypatch.setattr(settings, "EMBEDDING_PROVIDER", "none")
    reset_embedding_provider()
    unavailable = _call(client, batch.import_batch, dataset)
    assert unavailable["counts"]["embedding_not_applicable"] == 2
    _, reviews, vectors = client.portal.call(_stored_rows, [first_id, second_id])
    assert len(reviews) == 2
    assert not vectors
