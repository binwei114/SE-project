"""统一响应信封与异常处理（对齐 docs/spec/api.md 第 0 节）。

除 /test/hello 外，所有响应（含错误）均为信封格式：
{ "code": int, "message": str, "data": dict }
code 与 HTTP 状态码一致，message 为可读中文原因。
"""

from __future__ import annotations

from typing import Any, Optional

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.datastructures import MutableHeaders
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send


def ok(data: Any) -> dict:
    """成功响应信封。"""
    return {"code": 0, "message": "ok", "data": data}


class ApiError(Exception):
    """带业务状态码、中文原因与失败数据的异常。

    认证契约要求 429 与“已受理后 SMTP 失败”的 503 在 `data` 中返回
    `retry_after_seconds`（`docs/spec/phase3/auth_contract.md` §3.1），
    而 `HTTPException` 的 `detail` 只能携带字符串，故单独定义本异常。
    """

    def __init__(self, status_code: int, message: str, data: Optional[dict] = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message
        self.data = dict(data or {})


def _validation_message(errors: list[dict]) -> str:
    """把 pydantic 校验错误转成可读的中文原因。"""
    for err in errors:
        loc = [str(part) for part in err.get("loc", [])]
        field = loc[-1] if loc else ""
        err_type = err.get("type", "")
        if err_type == "json_invalid":
            return "请求体不是合法 JSON"
        if err_type == "missing":
            if field == "body":
                return "请求体缺失或不是合法 JSON"
            return f"缺少必填字段：{field}"
        if field == "message" and err_type in ("string_too_short",):
            return "message 不能为空"
        if err_type == "string_too_short":
            return f"{field} 不能为空"
        if err_type in ("int_parsing", "float_parsing", "string_type", "bool_parsing"):
            return f"参数 {field} 类型不合法"
        if err_type in ("greater_than_equal", "greater_than", "less_than_equal", "less_than"):
            return f"参数 {field} 取值不合法"
        if err_type == "extra_forbidden":
            return f"不支持的字段：{field}"
    return "请求参数不合法"


_NO_STORE = {"Cache-Control": "no-store"}


def is_private_api_path(path: str) -> bool:
    return any(path == prefix or path.startswith(prefix + "/") for prefix in ("/api/auth", "/api/me"))


class PrivateCacheControlMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not is_private_api_path(scope["path"]):
            await self.app(scope, receive, send)
            return

        async def send_private(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message).update(_NO_STORE)
            await send(message)

        await self.app(scope, receive, send_private)


def register_exception_handlers(app: FastAPI) -> None:
    """注册全局异常处理，保证错误响应统一为信封格式。"""

    app.add_middleware(PrivateCacheControlMiddleware)

    @app.exception_handler(ApiError)
    async def api_error_handler(request: Request, exc: ApiError) -> JSONResponse:
        headers = {}
        retry_after = exc.data.get("retry_after_seconds")
        if exc.status_code == 429 and isinstance(retry_after, int):
            headers["Retry-After"] = str(retry_after)
        return JSONResponse(
            status_code=exc.status_code,
            content={"code": exc.status_code, "message": exc.message, "data": exc.data},
            headers=headers or None,
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        default_messages = {404: "请求的资源不存在", 405: "请求方法不允许"}
        message = (
            exc.detail
            if isinstance(exc.detail, str) and exc.detail and exc.detail not in ("Not Found", "Method Not Allowed")
            else default_messages.get(exc.status_code, "请求失败")
        )
        return JSONResponse(
            status_code=exc.status_code,
            content={"code": exc.status_code, "message": message, "data": {}},
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        business = request.method == 'POST' and (request.url.path == '/api/mentors' or request.url.path.endswith('/resubmit'))
        reason = request.url.path.endswith(('/reject', '/withdraw'))
        errors = exc.errors()
        semantic = {'missing', 'url_parsing', 'url_scheme', 'string_too_long', 'string_too_short'}
        status = 400 if (business or reason) and any(e['type'] in semantic for e in errors) else 422
        return JSONResponse(
            status_code=status,
            content={"code": status, "message": _validation_message(exc.errors()), "data": {}},
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=500,
            content={"code": 500, "message": "服务器内部错误", "data": {}},
            headers=_NO_STORE if is_private_api_path(request.url.path) else None,
        )
