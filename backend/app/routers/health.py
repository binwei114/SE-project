"""健康检查与测试路由。"""

from fastapi import APIRouter

router = APIRouter(prefix="/test", tags=["health"])


@router.get("/hello")
def hello() -> dict:
    # 课程 demo 心跳接口，是统一信封的唯一例外（见 docs/spec/api.md 第 0 节）
    return {"message": "hello world"}