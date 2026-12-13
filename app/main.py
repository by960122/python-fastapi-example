import asyncio
from contextlib import asynccontextmanager, suppress

import structlog
from fastapi import FastAPI

from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import setup_logging

settings = get_settings()
# 必须先于业务模块导入: 数据源注册等导入期日志也要走统一出口
setup_logging(settings.logging)

from app.db import db  # noqa: E402
from app.routers import db as db_router  # noqa: E402
from app.routers import job  # noqa: E402
from app.routers import people  # noqa: E402
from app.services.job_scheduler import job_scheduler  # noqa: E402

logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 启动先探活一轮, 保证首批请求就有健康状态可用; 之后后台循环周期探活
    await asyncio.to_thread(db.ping_all)
    health_task = asyncio.create_task(db.health_loop())
    logger.info(
        "application started",
        app=settings.app_name,
        env=settings.env,
        mysql=db.snapshot(),
    )
    job_scheduler.start()
    yield
    job_scheduler.shutdown()
    health_task.cancel()
    with suppress(asyncio.CancelledError):
        await health_task
    db.dispose_all()
    logger.info("application stopped")


app = FastAPI(title=settings.app_name, lifespan=lifespan)
register_exception_handlers(app)
app.include_router(job.router)
app.include_router(db_router.router)
app.include_router(people.router)


@app.get("/")
async def root():
    return {"message": "Hello World"}


@app.get("/hello/{name}")
async def say_hello(name: str):
    return {"message": f"Hello {name}"}
