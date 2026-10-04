"""健康检查与测试路由。"""

from fastapi import APIRouter

router = APIRouter(prefix="/test", tags=["health"])


@router.get("/hello")
def hello() -> dict:
    return {"message": "hello world"}