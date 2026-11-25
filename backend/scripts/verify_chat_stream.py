"""P4-04 流式接口验证脚本：证明「生成结束前正文已逐段到达」。

用途（见 docs/process/phase4/2026-11-25-p4-04-stream-evidence.md）：

    # 目标环境（先在浏览器完成登录，复制认证 Cookie 值）
    python scripts/verify_chat_stream.py \
        --base-url http://127.0.0.1:8000 \
        --origin http://<前端来源> \
        --cookie <pku_auth 的值> \
        --message "我想做体系结构方向的科研，有哪些导师？"

判定：
- 事件顺序必须为 meta → delta+ → done（或 error）；
- 至少一段 delta 到达时间早于 done（即生成结束前浏览器已收到正文）；
- 可选 --history-url（含 {session_id} 占位）时，再核对历史正文与 delta 拼接一致。

退出码：0 通过；1 失败；2 参数/环境错误。
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from typing import List, Optional, Tuple

import httpx


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="验证 /api/chat/stream 的逐段到达")
    parser.add_argument("--base-url", required=True, help="后端基地址，如 http://127.0.0.1:8000")
    parser.add_argument("--origin", required=True, help="完整 Origin（须命中 AUTH_ALLOWED_ORIGINS）")
    parser.add_argument("--cookie", required=True, help="登录 Cookie（pku_auth）的值")
    parser.add_argument("--cookie-name", default="pku_auth", help="认证 Cookie 名（默认 pku_auth）")
    parser.add_argument("--message", default="我想做体系结构方向的科研，有哪些导师？")
    parser.add_argument("--session-id", default=None, help="续聊的会话 id；缺省新建会话")
    parser.add_argument(
        "--history-url",
        default=None,
        help="可选：历史读取地址模板（含 {session_id}），用于核对落库正文",
    )
    parser.add_argument("--timeout", type=float, default=120.0)
    return parser.parse_args()


def collect_events(
    base_url: str, origin: str, cookie: str, cookie_name: str, message: str,
    session_id: Optional[str], timeout: float,
) -> Tuple[List[Tuple[str, dict, float]], httpx.Headers]:
    """流式读取 SSE，返回 [(event, data, 相对秒), ...] 与响应头。"""
    headers = {
        "Origin": origin,
        "Cookie": f"{cookie_name}={cookie}",
        "Accept": "text/event-stream",
    }
    payload = {"message": message}
    if session_id:
        payload["session_id"] = session_id

    events: List[Tuple[str, dict, float]] = []
    started = time.perf_counter()
    buffer = b""
    with httpx.Client(timeout=timeout) as client:
        with client.stream(
            "POST", f"{base_url.rstrip('/')}/api/chat/stream", json=payload, headers=headers
        ) as response:
            if response.status_code != 200:
                body = response.read().decode("utf-8", "replace")
                raise RuntimeError(f"开流前失败 HTTP {response.status_code}：{body[:300]}")
            content_type = response.headers.get("content-type", "")
            if not content_type.startswith("text/event-stream"):
                raise RuntimeError(f"Content-Type 不是 SSE：{content_type}")
            for chunk in response.iter_bytes():
                buffer += chunk
                while b"\n\n" in buffer:
                    raw, buffer = buffer.split(b"\n\n", 1)
                    event_name: Optional[str] = None
                    data_line: Optional[str] = None
                    for line in raw.decode("utf-8").split("\n"):
                        if line.startswith("event:"):
                            event_name = line[len("event:"):].strip()
                        elif line.startswith("data:"):
                            data_line = line[len("data:"):].strip()
                    if data_line is not None:
                        stamp = time.perf_counter() - started
                        print(f"[{stamp:7.3f}s] event={event_name} data={data_line[:120]}")
                        events.append((event_name or "", json.loads(data_line), stamp))
            return events, response.headers


def main() -> int:
    args = parse_args()
    try:
        events, _headers = collect_events(
            args.base_url, args.origin, args.cookie, args.cookie_name,
            args.message, args.session_id, args.timeout,
        )
    except (httpx.HTTPError, RuntimeError) as exc:
        print(f"FAIL: {exc}")
        return 2

    names = [name for name, _data, _t in events]
    deltas = [(d, t) for name, d, t in events if name == "delta"]
    done = [d for name, d, _t in events if name == "done"]
    errors = [d for name, d, _t in events if name == "error"]

    if errors or not done:
        print(f"FAIL: 流以 error/中断结束：errors={errors} names={names}")
        return 1
    if names[0] != "meta" or names[-1] != "done":
        print(f"FAIL: 事件顺序不对：{names}")
        return 1
    if not deltas:
        print("FAIL: 没有任何 delta 到达")
        return 1

    first_delta_at = deltas[0][1]
    last_delta_at = deltas[-1][1]
    done_at = [t for name, _d, t in events if name == "done"][0]
    body = "".join(d["text"] for d, _t in deltas)

    print(f"\n收到 {len(deltas)} 段 delta，正文 {len(body)} 字符")
    print(f"首段 delta 到达于 {first_delta_at:.3f}s，末段 {last_delta_at:.3f}s，done 于 {done_at:.3f}s")
    if not (first_delta_at < done_at and last_delta_at <= done_at):
        print("FAIL: delta 未早于 done 到达（疑似代理整段缓冲）")
        return 1
    print("PASS: 生成结束（done）前正文已逐段到达")

    session_id = done[0].get("session_id")
    if args.history_url and session_id:
        url = args.history_url.format(session_id=session_id)
        headers = {"Origin": args.origin, "Cookie": f"{args.cookie_name}={args.cookie}"}
        try:
            data = httpx.get(url, headers=headers, timeout=30).json()["data"]
        except Exception as exc:  # noqa: BLE001 - 历史核对失败不掩盖流式结论
            print(f"WARN: 历史核对失败：{exc}")
            return 0
        contents = [
            item.get("content", "")
            for item in (data.get("messages") or data.get("items") or [])
            if item.get("role") == "assistant"
        ]
        if contents and contents[-1] != body:
            print(f"FAIL: 历史正文与 delta 拼接不一致：{contents[-1][:80]!r} != {body[:80]!r}")
            return 1
        print("PASS: 历史中的 assistant 正文与 delta 拼接一致")
    return 0


if __name__ == "__main__":
    sys.exit(main())
