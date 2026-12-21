"""FastAPI 应用入口。"""

import asyncio
import logging
import os
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from fastapi.responses import FileResponse, JSONResponse

from app.core.config import settings
from app.core.errors import register_exception_handlers
from app.db.maintenance import cleanup_expired_sessions, start_cleanup_task
from app.routers import health_router, ops_router, mentors_router, chat_router
from app.routers.auth import log_auth_readiness
from app.routers.auth import router as auth_router
from app.routers.account import router as account_router
from app.routers.favorites import router as favorites_router
from app.routers.interests import router as interests_router
from app.routers.submissions import router as submissions_router
from app.routers.review import router as review_router

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """启动时清理一次过期会话，之后按配置周期清理（含认证数据）。"""
    # 契约 §3.6/A.3.4：启动时检查配置，只记录不含秘密的错误并标识能力是否就绪
    log_auth_readiness(logger)

    try:
        await asyncio.wait_for(cleanup_expired_sessions(), timeout=5)
    except asyncio.TimeoutError:
        logger.warning("session cleanup on startup timed out")

    # 认证数据（过期验证码/登录记录/计数窗口、遗留 sending 置 failed）由启动维护任务
    # 创建后立即执行一次；此处不再额外开数据库会话，保证纯静态/探活用例不建连接池。
    cleanup_task = start_cleanup_task()
    try:
        yield
    finally:
        if cleanup_task is not None:
            cleanup_task.cancel()
            with suppress(asyncio.CancelledError):
                await cleanup_task


def create_app() -> FastAPI:
    app = FastAPI(
        lifespan=lifespan,
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description="面向本科生的科研方向与导师规划选择平台 - 后端 API",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)

    app.include_router(health_router)
    app.include_router(ops_router)
    app.include_router(mentors_router)
    app.include_router(chat_router)
    app.include_router(review_router)
    app.include_router(auth_router)
    app.include_router(account_router)
    app.include_router(favorites_router)
    app.include_router(interests_router)
    app.include_router(submissions_router)

    # 部署整合（P2-12）：设置 FRONTEND_DIST_DIR 指向前端 npm run build 产物后，
    # 页面与 /api 同源由本进程一并伺服；未设置（本地开发/纯 API）时保持原行为。
    dist_setting = os.getenv("FRONTEND_DIST_DIR", "").strip()
    dist_dir = Path(dist_setting) if dist_setting else None
    if dist_dir is not None and dist_dir.is_dir():
        _mount_spa(app, dist_dir.resolve())
    else:

        @app.get("/")
        def root() -> dict:
            return {
                "name": settings.APP_NAME,
                "version": settings.APP_VERSION,
                "docs": "/docs",
            }

    return app


def _mount_spa(app: FastAPI, dist_dir: Path) -> None:
    """挂载前端静态产物（约定见 docs/process/phase2/2026-11-03-p2-12-deploy-guide.md §12）。

    - 未命中文件的路径回退 index.html（SPA history 刷新回退），页面与 /api 同源；
    - api/、docs、openapi.json、test/ 前缀不回退，保持 JSON 404 信封与 Swagger 行为；
    - 目录穿越防护：解析后的真实路径必须仍在产物目录内。
    """

    @app.get("/", include_in_schema=False)
    async def spa_index() -> FileResponse:
        return FileResponse(dist_dir / "index.html")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa_fallback(full_path: str) -> FileResponse:
        if full_path.startswith(("api/", "docs", "openapi.json", "test/")):
            raise HTTPException(status_code=404, detail="请求的资源不存在")
        candidate = (dist_dir / full_path).resolve()
        if candidate.is_file() and candidate.is_relative_to(dist_dir):
            return FileResponse(candidate)
        index = dist_dir / "index.html"
        if not index.is_file():
            raise HTTPException(status_code=404, detail="前端产物未就绪")
        return FileResponse(index)


app = create_app()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host=settings.HOST, port=settings.PORT, reload=settings.DEBUG)
