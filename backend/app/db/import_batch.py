"""Import, inspect, and roll back controlled mentor batches."""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fastapi import HTTPException
from sqlalchemy import case, delete, func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.data.mentor_repository import MentorRepository
from app.data.vector_store import get_vector_store
from app.db.health import mask_dsn
from app.db.models import Mentor, MentorEmbedding, ReviewRecord
from app.db.seed import _sync_sequences
from app.db.session import dispose_engine, session_scope
from app.models.submission import Submission
from app.services.embedding import (
    MENTOR_EMBEDDING_FIELDS,
    EmbeddingError,
    build_mentor_text,
    get_embedding_provider,
)


def _batch_actor(batch_id: Any) -> str:
    if not isinstance(batch_id, str) or not re.fullmatch(r"[A-Za-z0-9._-]+", batch_id):
        raise ValueError("batch_id must match ^[A-Za-z0-9._-]+$")
    return f"batch:{batch_id}"


def validate_manifest_item(item: Any) -> Submission:
    """Validate a row and normalize the business fields using the submission model."""
    if not isinstance(item, dict):
        raise ValueError("item must be an object")
    person_key = item.get("person_key")
    if not isinstance(person_key, str) or not person_key.strip():
        raise ValueError("person_key is required")
    submission = Submission(**item).checked()
    if submission.source_url is None:
        raise ValueError("source_url is required")
    # PostgreSQL text and JSONB reject NUL, and the database connection uses UTF-8.
    strings = [
        submission.name, submission.title, submission.college, submission.major,
        submission.description, *submission.research_directions, *submission.topics,
        *submission.tags, *(paper.title for paper in submission.papers),
    ]
    for value in strings:
        if "\x00" in value:
            raise ValueError("business fields cannot contain NUL characters")
        value.encode("utf-8")
    return submission


def _failure(item: Any, reason: str, detail: str, **extra: Any) -> dict:
    row = item if isinstance(item, dict) else {}
    return {
        "person_key": row.get("person_key"),
        "name": row.get("name"),
        "source_url": row.get("source_url"),
        "reason": reason,
        "detail": detail,
        **extra,
    }


def _validate_rows(items: list) -> tuple[list[dict], list[dict]]:
    rows, failures = [], []
    person_keys: set[str] = set()
    source_urls: set[str] = set()
    for item in items:
        try:
            values = validate_manifest_item(item).model_dump(mode="json")
        except (ValueError, HTTPException) as exc:
            detail = str(exc.detail) if isinstance(exc, HTTPException) else str(exc)
            failures.append(_failure(item, "invalid_row", detail))
            continue

        person_key = item["person_key"]
        source_url = values["source_url"]
        if person_key in person_keys:
            failures.append(_failure(item, "duplicate_person_key", "person_key repeats in manifest"))
        elif source_url in source_urls:
            failures.append(_failure(item, "duplicate_source_url", "source_url repeats in manifest"))
        else:
            rows.append(dict(values, person_key=person_key))
            person_keys.add(person_key)
            source_urls.add(source_url)
    return rows, failures


def _ledger(batch_id: str, actor: str, dry_run: bool) -> dict:
    return {
        "batch_id": batch_id,
        "actor": actor,
        "dry_run": dry_run,
        "database": mask_dsn(settings.DATABASE_URL),
        "embedding_provider": None,
        "embedding_model": None,
    }


async def _lock_mentors(session: AsyncSession) -> None:
    # Serialize conflict checks and sequence synchronization with mentor writes.
    # EXCLUSIVE also blocks SELECT FOR UPDATE, which review takes before UPDATE.
    await session.execute(text("LOCK TABLE mentors IN EXCLUSIVE MODE"))


async def _delete_vectors(session: AsyncSession, mentor_ids: list[int]) -> None:
    if mentor_ids:
        await session.execute(
            delete(MentorEmbedding).where(MentorEmbedding.mentor_id.in_(mentor_ids))
        )


async def _embedding_targets(session: AsyncSession, mentor_ids: list[int]) -> list[Mentor]:
    # Flush business changes and reload updated_at as set by the database trigger.
    await session.flush()
    if not mentor_ids:
        return []
    stmt = (
        select(Mentor)
        .where(Mentor.id.in_(mentor_ids))
        .order_by(Mentor.id)
        .execution_options(populate_existing=True)
    )
    return list(await session.scalars(stmt))


async def _index_targets(targets: list[Mentor], ledger: dict) -> dict[int, str]:
    provider = get_embedding_provider()
    ledger.update(embedding_provider=provider.name, embedding_model=provider.model)
    if provider.available:
        targets = [mentor for mentor in targets if mentor.embedding_status != "ready"]

    results = {}
    size = max(1, settings.EMBEDDING_BATCH_SIZE)
    for start in range(0, len(targets), size):
        chunk = targets[start : start + size]
        vectors = None
        outcome = "not_applicable"
        if provider.available:
            try:
                vectors = await provider.embed_documents([build_mentor_text(m) for m in chunk])
                if len(vectors) != len(chunk):
                    raise EmbeddingError("embedding count does not match the requested chunk")
                outcome = "ready"
            except EmbeddingError:
                vectors = None
                outcome = "failed"

        # The mentor transaction has committed. Recheck its version after the provider
        # call so concurrent reviews or imports cannot leave an obsolete vector.
        versions = {mentor.id: mentor.updated_at for mentor in chunk}
        async with session_scope() as session:
            stmt = (
                select(Mentor)
                .where(Mentor.id.in_(versions))
                .order_by(Mentor.id)
                .with_for_update()
            )
            current = {mentor.id: mentor for mentor in await session.scalars(stmt)}
            store = await get_vector_store(session)
            for index, target in enumerate(chunk):
                mentor = current.get(target.id)
                if mentor is None:
                    results[target.id] = "not_applicable"
                    continue
                if mentor.status != "approved" or mentor.updated_at != versions[mentor.id]:
                    results[mentor.id] = mentor.embedding_status
                    continue
                if vectors is None:
                    await store.delete(mentor.id)
                else:
                    await store.upsert(
                        mentor.id, vectors[index], provider.model, list(MENTOR_EMBEDDING_FIELDS)
                    )
                mentor.embedding_status = outcome
                results[mentor.id] = outcome
    return results


async def _apply_import(
    rows: list[dict],
    existing: list[Mentor],
    ledger: dict,
    *,
    session: AsyncSession | None,
    should_embed: bool,
) -> list[int]:
    batch_id, actor, mode = ledger["batch_id"], ledger["actor"], ledger["mode"]
    repository = MentorRepository(session) if session is not None else None
    owned = [mentor for mentor in existing if mentor.created_by == actor]
    other = [
        mentor for mentor in existing
        if mentor.created_by not in (actor, "seed") and mentor.status in ("approved", "pending")
    ]
    incoming_sources = {row["source_url"] for row in rows}
    claimed_ids: set[int] = set()
    vector_ids, target_ids = [], []
    decision = "approve" if mode == "approved" else "submit"
    reason = (
        f"受控批次 {batch_id} 直接导入" if mode == "approved"
        else f"受控批次 {batch_id} 候选导入待审"
    )

    for row in rows:
        values = {key: value for key, value in row.items() if key != "person_key"}
        name, college = row["name"], row["college"]
        source_url, homepage_url = row["source_url"], row["homepage_url"]
        conflict = next((
            mentor for mentor in other
            if mentor.source_url == source_url
            or (homepage_url is not None and mentor.homepage_url == homepage_url and mentor.name == name)
        ), None)
        if conflict is not None:
            ledger["failures"].append(_failure(
                row, "conflict_existing_mentor", "source URL or name and homepage already exists",
                existing_mentor_id=conflict.id,
            ))
            ledger["counts"]["skipped_conflict"] += 1
            continue

        mentor = next((m for m in owned if m.source_url == source_url), None)
        if mentor is None:
            # Prefer each row's exact source match over a fallback match on name.
            mentor = next((
                m for m in owned
                if m.id not in claimed_ids and m.source_url not in incoming_sources
                and (m.name, m.college) == (name, college)
            ), None)
        previous = mentor.status if mentor is not None else None
        action = "inserted" if mentor is None else "updated"
        mentor_id = mentor.id if mentor is not None else None
        if mentor_id is not None:
            claimed_ids.add(mentor_id)

        reindex = (
            mentor is None or previous != mode
            or build_mentor_text(mentor) != build_mentor_text(SimpleNamespace(**values))
            or mentor.embedding_status != "ready"
        )
        embedding_status = "not_applicable"
        if mode == "approved" and not reindex:
            embedding_status = "ready"
        elif should_embed:
            embedding_status = "pending"

        if session is not None:
            if mentor is None:
                mentor = Mentor(**values, created_by=actor, status=mode, embedding_status=embedding_status)
                session.add(mentor)
                await session.flush()
                mentor_id = mentor.id
            else:
                for field, value in values.items():
                    setattr(mentor, field, value)
                mentor.status = mode
                mentor.embedding_status = embedding_status
                if embedding_status != "ready":
                    vector_ids.append(mentor_id)

            if previous != mode:
                if previous == "withdrawn":
                    await repository.record(mentor_id, "restore", reason, actor, "withdrawn", "pending")
                    previous = "pending"
                if previous != mode:
                    await repository.record(mentor_id, decision, reason, actor, previous, mode)
            if should_embed:
                target_ids.append(mentor_id)

        ledger["counts"][action] += 1
        ledger["succeeded"].append({
            "person_key": row["person_key"], "mentor_id": mentor_id,
            "name": name, "college": college, "status": mode, "embedding_status": embedding_status,
            "source_url": source_url, "homepage_url": homepage_url, "action": action,
        })

    if session is not None:
        await _delete_vectors(session, vector_ids)
    return target_ids


def _embedding_counts(statuses: Iterable[str]) -> dict[str, int]:
    counts = Counter(statuses)
    return {f"embedding_{status}": counts[status] for status in ("ready", "failed", "not_applicable")}


async def import_batch(
    manifest: dict,
    *,
    batch_id: str | None = None,
    mode: str = "approved",
    dry_run: bool = False,
    offline: bool = False,
    skip_embedding: bool = False,
    withdraw_seed: bool = False,
) -> dict:
    """Import valid rows or report projected actions without writing in dry runs."""
    version = manifest.get("schema_version") if isinstance(manifest, dict) else None
    if type(version) is not int or version != 1:
        raise ValueError("manifest schema_version must be 1")
    items = manifest.get("items")
    if not isinstance(items, list):
        raise ValueError("manifest items must be an array")
    batch_id = manifest.get("batch_id") if batch_id is None else batch_id
    actor = _batch_actor(batch_id)
    if mode not in ("approved", "pending"):
        raise ValueError("mode must be approved or pending")
    if offline and not dry_run:
        raise ValueError("--offline requires --dry-run")

    rows, failures = _validate_rows(items)
    counts = dict(
        manifest_items=len(items), inserted=0, updated=0, skipped_conflict=0,
        invalid_rows=len(failures), seed_withdrawn=0,
    )
    ledger = _ledger(batch_id, actor, dry_run)
    ledger.update(mode=mode, offline=offline, counts=counts, succeeded=[], failures=failures)
    should_embed = mode == "approved" and not skip_embedding
    targets = []
    if offline:
        await _apply_import(rows, [], ledger, session=None, should_embed=False)
    else:
        async with session_scope() as session:
            if not dry_run:
                await _lock_mentors(session)
            existing = list(await session.scalars(select(Mentor).order_by(Mentor.id)))
            target_ids = await _apply_import(
                rows, existing, ledger, session=None if dry_run else session,
                should_embed=should_embed and not dry_run,
            )

            if withdraw_seed:
                seeds = [m for m in existing if m.created_by == "seed" and m.status == "approved"]
                counts["seed_withdrawn"] = len(seeds)
                if not dry_run:
                    repository = MentorRepository(session)
                    for mentor in seeds:
                        mentor.status = "withdrawn"
                        mentor.embedding_status = "not_applicable"
                        await repository.record(
                            mentor.id, "withdraw", f"真实导师批次 {batch_id} 导入，隔离虚构演示数据",
                            actor, "approved", "withdrawn",
                        )
                    await _delete_vectors(session, [m.id for m in seeds])

            if dry_run:
                await session.rollback()
            else:
                targets = await _embedding_targets(session, target_ids)
                await _sync_sequences(session)

    if not dry_run and should_embed:
        results = await _index_targets(targets, ledger)
        for row in ledger["succeeded"]:
            row["embedding_status"] = results.get(row["mentor_id"], row["embedding_status"])
    counts.update(_embedding_counts(row["embedding_status"] for row in ledger["succeeded"]))
    return ledger


async def rollback_batch(
    batch_id: str,
    *,
    restore_seed: bool = False,
    skip_embedding: bool = False,
    dry_run: bool = False,
) -> dict:
    """Delete a batch and optionally put the withdrawn seed data back into service."""
    actor = _batch_actor(batch_id)
    ledger = _ledger(batch_id, actor, dry_run)
    owned_ids = select(Mentor.id).where(Mentor.created_by == actor)
    targets = []
    async with session_scope() as session:
        if dry_run:
            await session.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
        else:
            await _lock_mentors(session)
        counts = {
            "mentors_deleted": await session.scalar(select(func.count()).select_from(owned_ids.subquery())),
            "review_records_deleted": await session.scalar(
                select(func.count()).select_from(ReviewRecord).where(ReviewRecord.mentor_id.in_(owned_ids))
            ),
            "mentor_embeddings_deleted": await session.scalar(
                select(func.count()).select_from(MentorEmbedding).where(MentorEmbedding.mentor_id.in_(owned_ids))
            ),
            "seed_restored": 0,
        }
        if not dry_run:
            await session.execute(delete(Mentor).where(Mentor.created_by == actor))
            if await session.scalar(owned_ids.limit(1)) is not None:
                raise RuntimeError("batch mentors remain after deletion")

        seed_ids = []
        if restore_seed:
            seeds = list(await session.scalars(
                select(Mentor).where(Mentor.created_by == "seed", Mentor.status == "withdrawn")
                .order_by(Mentor.id)
            ))
            counts["seed_restored"] = len(seeds)
            if not dry_run:
                reason = f"受控批次 {batch_id} 回滚，恢复虚构演示数据"
                repository = MentorRepository(session)
                for mentor in seeds:
                    await repository.record(mentor.id, "restore", reason, actor, "withdrawn", "pending")
                    await repository.record(mentor.id, "approve", reason, actor, "pending", "approved")
                    mentor.status = "approved"
                    mentor.embedding_status = "not_applicable" if skip_embedding else "pending"
                seed_ids = [m.id for m in seeds]
                await _delete_vectors(session, seed_ids)

        if dry_run:
            await session.rollback()
        else:
            targets = await _embedding_targets(session, [] if skip_embedding else seed_ids)
            await _sync_sequences(session)

    statuses: Iterable[str] = []
    if restore_seed and not dry_run:
        if skip_embedding:
            statuses = ["not_applicable"] * counts["seed_restored"]
        else:
            results = await _index_targets(targets, ledger)
            statuses = results.values()
    counts.update(_embedding_counts(statuses))
    ledger["counts"] = counts
    return ledger


async def batch_status(batch_id: str | None = None) -> dict:
    actor = _batch_actor(batch_id) if batch_id is not None else None
    group = case(
        (Mentor.created_by.startswith("user:"), "user:*"),
        else_=Mentor.created_by,
    ).label("created_by_group")
    stmt = (
        select(group, Mentor.status, Mentor.embedding_status, func.count().label("count"))
        .group_by(group, Mentor.status, Mentor.embedding_status)
        .order_by(group, Mentor.status, Mentor.embedding_status)
    )
    if actor is not None:
        stmt = stmt.where(Mentor.created_by == actor)
    async with session_scope() as session:
        await session.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
        groups = [dict(row) for row in (await session.execute(stmt)).mappings()]
        total = await session.scalar(select(func.count()).select_from(MentorEmbedding))
    return {
        "batch_id": batch_id,
        "database": mask_dsn(settings.DATABASE_URL),
        "mentors": groups,
        "mentor_embeddings": total,
    }


async def _run(args: argparse.Namespace) -> dict:
    try:
        if args.command == "import":
            manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
            return await import_batch(
                manifest, batch_id=args.batch_id, mode=args.mode, dry_run=args.dry_run,
                offline=args.offline, skip_embedding=args.skip_embedding, withdraw_seed=args.withdraw_seed,
            )
        if args.command == "rollback":
            return await rollback_batch(
                args.batch_id, restore_seed=args.restore_seed,
                skip_embedding=args.skip_embedding, dry_run=args.dry_run,
            )
        return await batch_status(args.batch_id)
    finally:
        if not getattr(args, "offline", False):
            await dispose_engine()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    importer = commands.add_parser("import", help="import a mentor manifest")
    importer.add_argument("--manifest", required=True, type=Path)
    importer.add_argument("--batch-id")
    importer.add_argument("--mode", choices=("approved", "pending"), default="approved")
    importer.add_argument("--offline", action="store_true", help="validate without accessing the database")
    importer.add_argument("--withdraw-seed", action="store_true")
    rollback = commands.add_parser("rollback", help="delete a batch and its dependent rows")
    rollback.add_argument("--batch-id", required=True)
    rollback.add_argument("--restore-seed", action="store_true")
    for command in (importer, rollback):
        command.add_argument("--dry-run", action="store_true", help="report projected changes")
        command.add_argument("--skip-embedding", action="store_true")
        command.add_argument("--ledger-out", type=Path)
    status = commands.add_parser("status", help="report mentor and vector counts")
    status.add_argument("--batch-id", help="only show mentor groups for this batch")
    status.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)
    try:
        result = asyncio.run(_run(args))
        payload = json.dumps(result, ensure_ascii=False, indent=2)
        # Keep invalid manifest metadata serializable even for lone JSON surrogates.
        payload = payload.encode("utf-8", errors="backslashreplace").decode("utf-8")
        ledger_out = getattr(args, "ledger_out", None)
        if ledger_out is not None:
            ledger_out.write_text(payload + "\n", encoding="utf-8")
    except (OSError, ValueError, RuntimeError, SQLAlchemyError) as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 1

    if args.command == "status" and not args.json:
        print(f"Database: {result['database']}")
        print(f"{'created_by_group':<30} {'status':<12} {'embedding_status':<16} count")
        for row in result["mentors"]:
            print(f"{row['created_by_group']:<30} {row['status']:<12} {row['embedding_status']:<16} {row['count']}")
        print(f"Total mentor_embeddings: {result['mentor_embeddings']}")
    else:
        print(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
