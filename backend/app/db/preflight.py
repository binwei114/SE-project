"""目标机 PostgreSQL / pgvector / 表结构预检。

用法（在 `backend/` 目录下）：

    python -m app.db.preflight                                  # 终端打印
    python -m app.db.preflight --out ../docs/process/phase2/evidence/database/preflight-2026-11-01.txt
    python -m app.db.preflight --pg-prefix ~/pgsql --pgdata ~/pgdata --pgport 55432
    python -m app.db.preflight --check-embedding                # 顺带真调一次 embedding

检查项：配置 → 连接 → PostgreSQL 版本 → pgvector 扩展 → 表 → 索引 → 向量维度
→ Alembic 版本 → 主键序列 → bootstrap 产物（默认用户态 PGHOME）。

退出码：0 = 无 FAIL；1 = 有 FAIL（WARN/SKIP 不影响退出码）。
证据文件不放真实口令：连接串一律打码，embedding key 不打印。
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path
from typing import List, Optional, Tuple

from sqlalchemy import text

from app.core.config import settings
from app.db.health import (
    REQUIRED_INDEXES,
    REQUIRED_TABLES,
    check_database,
    mask_dsn,
)
from app.db.session import dispose_engine, session_scope

BACKEND_DIR = Path(__file__).resolve().parents[2]

PASS = "PASS"
WARN = "WARN"
FAIL = "FAIL"
SKIP = "SKIP"

Report = List[Tuple[str, str, str]]  # (级别, 检查项, 说明)


def _record(report: Report, level: str, item: str, detail: str) -> None:
    report.append((level, item, detail))


def _expand(path: str) -> Path:
    return Path(os.path.expandvars(os.path.expanduser(path)))


async def _check_sequence(report: Report) -> None:
    """种子使用固定 id，序列没推进会导致后续插入主键冲突。"""
    try:
        async with session_scope() as session:
            seq_name = (
                await session.execute(text("SELECT pg_get_serial_sequence('mentors', 'id')"))
            ).scalar_one_or_none()
            if not seq_name:
                _record(report, WARN, "mentors.id 序列", "未找到关联序列（可能为 identity 列）")
                return
            last_value, is_called = (
                await session.execute(text(f"SELECT last_value, is_called FROM {seq_name}"))
            ).one()
            max_id = (
                await session.execute(text("SELECT COALESCE(max(id), 0) FROM mentors"))
            ).scalar_one()
    except Exception as exc:  # noqa: BLE001
        _record(report, FAIL, "mentors.id 序列", f"读取失败：{type(exc).__name__}: {exc}")
        return

    effective = last_value if is_called else last_value - 1
    if effective >= max_id:
        _record(
            report,
            PASS,
            "mentors.id 序列",
            f"last_value={last_value}, is_called={is_called}, max(id)={max_id}",
        )
    else:
        _record(
            report,
            FAIL,
            "mentors.id 序列",
            f"last_value={last_value} 小于 max(id)={max_id}，请重跑 python -m app.db.seed",
        )


def _check_alembic(report: Report, current: Optional[str]) -> None:
    try:
        from alembic.config import Config
        from alembic.script import ScriptDirectory

        cfg = Config(str(BACKEND_DIR / "alembic.ini"))
        head = ScriptDirectory.from_config(cfg).get_current_head()
    except Exception as exc:  # noqa: BLE001
        _record(report, WARN, "Alembic 版本", f"无法读取迁移脚本：{type(exc).__name__}: {exc}")
        return

    if current is None:
        _record(report, FAIL, "Alembic 版本", f"数据库未迁移（head={head}），请执行 alembic upgrade head")
    elif current == head:
        _record(report, PASS, "Alembic 版本", f"current={current} = head")
    else:
        _record(report, WARN, "Alembic 版本", f"current={current} != head={head}，请执行 alembic upgrade head")


def _check_bootstrap(report: Report, pg_prefix: str, pgdata: str, pgport: str) -> None:
    """核验 scripts/bootstrap_pg.sh 的产物（用户态 PostgreSQL + pgvector）。"""
    prefix = _expand(pg_prefix)
    data = _expand(pgdata)
    postgres_bin = prefix / "bin" / "postgres"
    vector_lib_candidates = list((prefix / "lib").glob("postgresql/vector*.so")) if (prefix / "lib").exists() else []

    if not postgres_bin.exists():
        _record(
            report,
            SKIP,
            "bootstrap 产物",
            f"未找到 {postgres_bin}（非目标机或尚未执行 bash scripts/bootstrap_pg.sh）",
        )
        return

    _record(report, PASS, "bootstrap 产物", f"已编译 PostgreSQL：{postgres_bin}")
    _record(
        report,
        PASS if (data / "PG_VERSION").exists() else WARN,
        "bootstrap 数据目录",
        f"{data}/PG_VERSION {'存在' if (data / 'PG_VERSION').exists() else '缺失，需 initdb'}",
    )
    _record(
        report,
        PASS if vector_lib_candidates else WARN,
        "bootstrap pgvector",
        f"{vector_lib_candidates[0] if vector_lib_candidates else '未找到 vector*.so'}",
    )
    _record(report, SKIP, "bootstrap 监听端口", f"脚本默认 {pgport}；实际以 pg_ctl status 为准")


async def _check_embedding(report: Report) -> None:
    from app.services.embedding import EmbeddingError, get_embedding_provider

    provider = get_embedding_provider()
    if not provider.available:
        _record(
            report,
            SKIP,
            "embedding provider",
            f"provider={provider.name} 未配置，RAG 将降级为关键词检索（接口结构不变）",
        )
        return
    try:
        vector = await provider.embed_query("科研方向检索连通性测试")
    except EmbeddingError as exc:
        _record(report, FAIL, "embedding provider", f"{provider.name} 调用失败：{exc}")
        return
    finally:
        await provider.aclose()
    _record(
        report,
        PASS,
        "embedding provider",
        f"provider={provider.name} model={provider.model} 返回 {len(vector)} 维",
    )


async def run_preflight(
    pg_prefix: str = "~/pgsql",
    pgdata: str = "~/pgdata",
    pgport: str = "55432",
    check_embedding: bool = False,
) -> Tuple[Report, bool]:
    report: Report = []

    _record(report, PASS, "配置 DATABASE_URL", mask_dsn(settings.DATABASE_URL))
    _record(
        report,
        PASS,
        "配置 embedding",
        f"provider={settings.EMBEDDING_PROVIDER} dim={settings.EMBEDDING_DIM} "
        f"model={settings.EMBEDDING_MODEL or '<未配置>'} configured={settings.embedding_configured}",
    )

    info = await check_database(with_tables=True)
    if not info["available"]:
        _record(report, FAIL, "数据库连接", str(info["error"]))
        return report, False

    _record(report, PASS, "数据库连接", info["server_version"] or "已连接")

    if info["pgvector_version"]:
        _record(report, PASS, "pgvector 扩展", f"extversion={info['pgvector_version']}")
    else:
        _record(report, FAIL, "pgvector 扩展", "未安装，请执行 CREATE EXTENSION vector;")

    try:
        async with session_scope() as session:
            probe = (await session.execute(text("SELECT '[1,2,3]'::vector"))).scalar_one()
        _record(report, PASS, "vector 类型可用", f"SELECT '[1,2,3]'::vector -> {probe}")
    except Exception as exc:  # noqa: BLE001
        _record(report, FAIL, "vector 类型可用", f"{type(exc).__name__}: {exc}")

    for table in REQUIRED_TABLES:
        if table in info["tables"]:
            _record(report, PASS, f"表 {table}", f"{info['tables'][table]} 行")
        else:
            _record(report, FAIL, f"表 {table}", "缺失，请执行 alembic upgrade head")

    if info["missing_indexes"]:
        _record(report, FAIL, "索引", f"缺失：{', '.join(info['missing_indexes'])}")
    else:
        _record(report, PASS, "索引", f"{len(REQUIRED_INDEXES)} 个索引齐全")

    if info["embedding_dim"] is None:
        _record(report, WARN, "向量维度", "无法读取 mentor_embeddings.embedding（表可能缺失）")
    elif info["embedding_dim"] == settings.EMBEDDING_DIM:
        _record(report, PASS, "向量维度", f"vector({info['embedding_dim']}) = EMBEDDING_DIM")
    else:
        _record(
            report,
            FAIL,
            "向量维度",
            f"库中 vector({info['embedding_dim']}) 与 EMBEDDING_DIM={settings.EMBEDDING_DIM} 不一致",
        )

    _check_alembic(report, info["alembic_version"])
    await _check_sequence(report)
    _check_bootstrap(report, pg_prefix, pgdata, pgport)
    if check_embedding:
        await _check_embedding(report)

    return report, True


def format_report(report: Report) -> str:
    width = max((len(item) for _, item, _ in report), default=8)
    lines = ["== 数据库预检报告（P2-02）=="]
    for level, item, detail in report:
        lines.append(f"[{level}] {item.ljust(width)}  {detail}")
    failed = sum(1 for level, _, _ in report if level == FAIL)
    warned = sum(1 for level, _, _ in report if level == WARN)
    lines.append("")
    lines.append(f"合计：FAIL={failed} WARN={warned} 检查项={len(report)}")
    lines.append("结论：" + ("通过" if failed == 0 else "未通过（见 FAIL 行）"))
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="PostgreSQL / pgvector / 表结构预检")
    parser.add_argument("--pg-prefix", default=os.environ.get("PG_PREFIX", "~/pgsql"))
    parser.add_argument("--pgdata", default=os.environ.get("PGDATA", "~/pgdata"))
    parser.add_argument("--pgport", default=os.environ.get("PGPORT", "55432"))
    parser.add_argument("--check-embedding", action="store_true", help="真调一次 embedding 接口")
    parser.add_argument("--out", default=None, help="把报告写入文件（UTF-8）")
    args = parser.parse_args(argv)

    async def _run() -> Tuple[Report, bool]:
        try:
            return await run_preflight(
                pg_prefix=args.pg_prefix,
                pgdata=args.pgdata,
                pgport=args.pgport,
                check_embedding=args.check_embedding,
            )
        finally:
            await dispose_engine()

    report, connected = asyncio.run(_run())
    text_report = format_report(report)
    print(text_report)

    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text_report + "\n", encoding="utf-8")
        print(f"\n报告已写入：{out_path}")

    has_fail = any(level == FAIL for level, _, _ in report)
    return 0 if connected and not has_fail else 1


if __name__ == "__main__":
    sys.exit(main())
