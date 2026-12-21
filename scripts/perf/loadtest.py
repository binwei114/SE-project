#!/usr/bin/env python3
"""Small closed-loop load generator for SE-project performance checks.

The script uses a shared asynchronous HTTP client, one closed-loop worker per
concurrency slot, and records end-to-end request latency (including response
body read). It intentionally supports only
the public read paths, HTML entry pages, and the authenticated chat endpoint.
It never calls the verification-code send/login endpoints.

Example:
    python scripts/perf/loadtest.py \
      --base-url http://127.0.0.1:8000 \
      --scenario public-api --concurrency 20 --duration 60 \
      --output /tmp/public-api-20.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import platform
import socket
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

import httpx


@dataclass(frozen=True)
class Target:
    name: str
    method: str
    path: str
    weight: int = 1
    kind: Literal["api", "page"] = "api"
    payload: dict[str, Any] | None = None


SCENARIOS: dict[str, list[Target]] = {
    "public-api": [
        Target("mentor_list_page_1", "GET", "/api/mentors?page=1&page_size=20", weight=5),
        Target("mentor_list_page_2", "GET", "/api/mentors?page=2&page_size=20", weight=2),
        Target("mentor_detail_23", "GET", "/api/mentors/23", weight=2),
        Target("health", "GET", "/health", weight=1),
    ],
    "pages": [
        Target("home", "GET", "/", weight=3, kind="page"),
        Target("mentor_library", "GET", "/mentors", weight=3, kind="page"),
        Target("login_page", "GET", "/login", weight=1, kind="page"),
    ],
    "chat": [
        Target(
            "chat_json",
            "POST",
            "/api/chat",
            weight=1,
            payload={"message": "人工智能方向有哪些导师？"},
        ),
    ],
}


@dataclass
class Observation:
    latency_ms: float
    success: bool
    status: int | None
    error: str | None = None


def percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    rank = max(1, math.ceil((pct / 100.0) * len(ordered)))
    return ordered[min(rank - 1, len(ordered) - 1)]


def summarize(values: list[float]) -> dict[str, float | None]:
    if not values:
        return {
            "min_ms": None,
            "mean_ms": None,
            "p50_ms": None,
            "p90_ms": None,
            "p95_ms": None,
            "p99_ms": None,
            "max_ms": None,
        }
    return {
        "min_ms": round(min(values), 3),
        "mean_ms": round(sum(values) / len(values), 3),
        "p50_ms": round(percentile(values, 50) or 0.0, 3),
        "p90_ms": round(percentile(values, 90) or 0.0, 3),
        "p95_ms": round(percentile(values, 95) or 0.0, 3),
        "p99_ms": round(percentile(values, 99) or 0.0, 3),
        "max_ms": round(max(values), 3),
    }


async def request_once(
    client: httpx.AsyncClient,
    base_url: str,
    target: Target,
    headers: dict[str, str],
) -> Observation:
    started = time.perf_counter()
    try:
        response = await client.request(
            target.method,
            f"{base_url.rstrip('/')}{target.path}",
            json=target.payload,
            headers=headers,
        )
        latency_ms = (time.perf_counter() - started) * 1000
        if target.kind == "page":
            content_type = response.headers.get("content-type", "")
            if response.status_code != 200 or "text/html" not in content_type:
                return Observation(latency_ms, False, response.status_code, "page_not_html")
            return Observation(latency_ms, True, response.status_code)

        if response.status_code != 200:
            return Observation(latency_ms, False, response.status_code, f"http_{response.status_code}")
        try:
            body = response.json()
        except ValueError:
            return Observation(latency_ms, False, response.status_code, "non_json")
        if not isinstance(body, dict) or body.get("code") != 0:
            return Observation(latency_ms, False, response.status_code, "business_error")
        return Observation(latency_ms, True, response.status_code)
    except httpx.TimeoutException:
        return Observation((time.perf_counter() - started) * 1000, False, None, "timeout")
    except Exception as exc:  # noqa: BLE001 - diagnostic summary must not abort the run
        return Observation(
            (time.perf_counter() - started) * 1000,
            False,
            None,
            f"{type(exc).__name__}: {exc}"[:200],
        )


async def run_phase(
    *,
    base_url: str,
    targets: list[Target],
    concurrency: int,
    duration: float,
    headers: dict[str, str],
    record: bool,
    timeout: float,
    think_time: float,
) -> list[Observation]:
    expanded: list[Target] = []
    for target in targets:
        expanded.extend([target] * max(1, target.weight))
    if not expanded:
        raise ValueError("scenario has no targets")

    limits = httpx.Limits(
        max_connections=max(10, concurrency + 10),
        max_keepalive_connections=max(10, concurrency),
    )
    observations: list[Observation] = []
    deadline = time.perf_counter() + duration

    async with httpx.AsyncClient(
        timeout=httpx.Timeout(timeout),
        limits=limits,
        follow_redirects=False,
    ) as client:

        async def worker(worker_id: int) -> None:
            index = worker_id
            while time.perf_counter() < deadline:
                target = expanded[index % len(expanded)]
                observation = await request_once(client, base_url, target, headers)
                if record:
                    observations.append(observation)
                index += 1
                if think_time > 0:
                    await asyncio.sleep(think_time)

        await asyncio.gather(*(worker(i) for i in range(concurrency)))
    return observations


def read_cookie(path: str | None) -> str | None:
    if not path:
        return None
    token = Path(path).read_text(encoding="utf-8").strip()
    if not token:
        raise SystemExit("cookie file is empty")
    return token


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--scenario", choices=sorted(SCENARIOS), default="public-api")
    parser.add_argument("--concurrency", type=int, default=20)
    parser.add_argument("--duration", type=float, default=60.0)
    parser.add_argument("--warmup", type=float, default=5.0)
    parser.add_argument(
        "--think-time",
        type=float,
        default=0.0,
        help="Seconds each virtual user waits after a completed request.",
    )
    parser.add_argument("--timeout", type=float, default=60.0)
    parser.add_argument("--cookie-file")
    parser.add_argument(
        "--origin",
        help="Origin header; defaults to --base-url when a cookie is supplied.",
    )
    parser.add_argument("--label", default="")
    parser.add_argument("--output")
    return parser.parse_args()


async def main() -> int:
    args = parse_args()
    if args.concurrency < 1 or args.duration <= 0 or args.warmup < 0:
        raise SystemExit("concurrency/duration/warmup must be positive")
    if args.scenario == "pages" and args.cookie_file:
        raise SystemExit("pages scenario does not use a cookie")
    if args.scenario == "chat" and not args.cookie_file:
        raise SystemExit("chat scenario requires --cookie-file")

    token = read_cookie(args.cookie_file)
    headers: dict[str, str] = {}
    if token:
        headers["Cookie"] = f"pku_auth={token}"
        headers["Origin"] = (args.origin or args.base_url).rstrip("/")

    targets = SCENARIOS[args.scenario]
    started_at = datetime.now(timezone.utc).isoformat()
    if args.warmup:
        await run_phase(
            base_url=args.base_url,
            targets=targets,
            concurrency=min(5, args.concurrency),
            duration=args.warmup,
            headers=headers,
            record=False,
            timeout=args.timeout,
            think_time=args.think_time,
        )

    measure_start = time.perf_counter()
    observations = await run_phase(
        base_url=args.base_url,
        targets=targets,
        concurrency=args.concurrency,
        duration=args.duration,
        headers=headers,
        record=True,
        timeout=args.timeout,
        think_time=args.think_time,
    )
    measured_seconds = time.perf_counter() - measure_start

    latencies = [item.latency_ms for item in observations]
    success = [item for item in observations if item.success]
    errors = [item for item in observations if not item.success]
    status_counts: dict[str, int] = {}
    for item in observations:
        key = "transport" if item.status is None else str(item.status)
        status_counts[key] = status_counts.get(key, 0) + 1
    error_counts: dict[str, int] = {}
    for item in errors:
        key = item.error or "unknown"
        error_counts[key] = error_counts.get(key, 0) + 1

    result = {
        "label": args.label,
        "started_at_utc": started_at,
        "base_url": args.base_url,
        "scenario": args.scenario,
        "concurrency": args.concurrency,
        "duration_seconds": args.duration,
        "warmup_seconds": args.warmup,
        "think_time_seconds": args.think_time,
        "measured_seconds": round(measured_seconds, 3),
        "targets": [target.name for target in targets],
        "requests": len(observations),
        "success": len(success),
        "failed": len(errors),
        "success_rate_pct": round((100.0 * len(success) / len(observations)) if observations else 0.0, 3),
        "requests_per_second": round(len(observations) / measured_seconds, 3) if measured_seconds else None,
        "latency": summarize(latencies),
        "status_counts": dict(sorted(status_counts.items())),
        "error_counts": dict(sorted(error_counts.items())),
        "host": {
            "hostname": socket.gethostname(),
            "platform": platform.platform(),
            "python": sys.version.split()[0],
            "cpu_count": os.cpu_count(),
        },
    }
    if args.output:
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    summary = {key: result[key] for key in ("requests", "success", "failed", "success_rate_pct", "requests_per_second", "latency")}
    print(json.dumps({"label": args.label, "scenario": args.scenario, "concurrency": args.concurrency, **summary}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
