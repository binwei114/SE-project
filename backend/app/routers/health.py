"""健康检查与测试路由。"""

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.core.errors import ok
from app.db.health import check_database

router = APIRouter(prefix="/test", tags=["health"])
ops_router = APIRouter(tags=["health"])


@router.get("/hello")
def hello() -> dict:
    # 课程 demo 心跳接口，是统一信封的唯一例外（见 docs/spec/api.md 第 0 节）
    return {"message": "hello world"}


@ops_router.get("/health")
async def health() -> JSONResponse:
    """运维探活：只探测数据库连通性，不替代业务接口。"""
    info = await check_database(with_tables=False)
    if info["available"]:
        return JSONResponse(
            status_code=200,
            content=ok({"status": "ok", "database": "ok"}),
        )
    return JSONResponse(
        status_code=503,
        content={
            "code": 503,
            "message": "数据库不可用",
            "data": {"status": "degraded", "database": "unavailable"},
        },
    )
