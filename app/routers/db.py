from typing import Any

from fastapi import APIRouter
from sqlalchemy import text

from app.db import db
from app.db.context import DatabaseContext
from app.schemas.common import R

router = APIRouter(prefix="/db", tags=["database"])


@router.get("/health", response_model=R[dict[str, Any]], summary="各数据源节点健康状态")
async def health() -> R[dict[str, Any]]:
    return R.ok(db.snapshot())


# sync def: FastAPI 自动放线程池跑, 适配 PyMySQL 同步驱动, 不阻塞事件循环
@router.get("/ping", response_model=R[dict[str, Any]], summary="在当前解析节点上执行 SELECT 1")
def ping() -> R[dict[str, Any]]:
    node = DatabaseContext.current()
    with db.session() as sess:
        sess.execute(text("SELECT 1"))
    return R.ok({"node": node, "ok": True})