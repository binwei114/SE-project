"""FastAPI 应用入口。"""

from fastapi import FastAPI,Request
from fastapi.middleware.cors import CORSMiddleware

from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.core.errors import register_exception_handlers
from app.routers import health_router, mentors_router, chat_router


def create_app() -> FastAPI:
    app = FastAPI(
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
    app.include_router(mentors_router)
    app.include_router(chat_router)

    @app.get("/")
    def root() -> dict:
        return {
            "name": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "docs": "/docs",
        }

    return app


app = create_app()

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    # 收集字段级错误信息
    errors = exc.errors()
#    msg = "; ".join(
#        f"{'.'.join(str(x) for x in e['loc'])}: {e['msg']}" for e in errors
#    ) or "参数校验失败"
    msg = "参数校验失败"

    return JSONResponse(
        status_code=422,              # 若希望 HTTP 也是 200，就写 200；想保持 422 就写 422
        content={
            "code": 422,
            "message": msg,
            "data": {},
        },
    )

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host=settings.HOST, port=settings.PORT, reload=settings.DEBUG)