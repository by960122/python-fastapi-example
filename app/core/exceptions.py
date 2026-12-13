"""全局异常处理, 对应 Spring 的 @ControllerAdvice + @ExceptionHandler.

FastAPI 的 exception_handler 按异常类型全局拦截, 失败路径统一转 R.fail;
成功路径由 router 显式 return R.ok(...), 不用 middleware 自动包装
( middleware 会把 /docs、/openapi.json 也包进去, 弄坏框架自带路由).
HTTP 状态码与 body 的 code 同步.
"""

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.schemas.common import R

logger = structlog.get_logger(__name__)


class BizException(Exception):
    """业务异常: service 层主动抛, code 取 HTTP 语义(400/403/404/409/500...)."""

    def __init__(self, message: str, code: int = 500):
        self.code = code
        self.message = message
        super().__init__(message)


def _fail_response(code: int, message: str) -> JSONResponse:
    # mode="json": 保证 datetime 等类型已转成可 JSON 序列化值
    return JSONResponse(status_code=code, content=R.fail(message, code).model_dump(mode="json"))


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        # 聚合所有字段错误: "body.cron: Value error, ...; body.job_name: ..."
        msg = "; ".join(
            f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()
        )
        logger.warning("request validation failed", path=request.url.path, errors=msg)
        return _fail_response(422, msg)

    @app.exception_handler(BizException)
    async def biz_handler(request: Request, exc: BizException) -> JSONResponse:
        logger.warning("biz error", path=request.url.path, code=exc.code, message=exc.message)
        return _fail_response(exc.code, exc.message)

    @app.exception_handler(StarletteHTTPException)
    async def http_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return _fail_response(exc.status_code, str(exc.detail))

    @app.exception_handler(Exception)
    async def unhandled_handler(request: Request, exc: Exception) -> JSONResponse:
        # 堆栈进日志, 响应不泄漏内部细节
        logger.exception("unhandled error", path=request.url.path)
        return _fail_response(500, "内部错误")