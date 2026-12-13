"""Repository 基类: 直接接收 SQL 文本, 行映射造对象, TypeHandler 统一转换.

不用 ORM: 小表关联写原生 SQL 更直观; query_as 支持 join 结果映射到独立行模型.
数据源透明: session() 内部走 DatabaseContext.current() 健康感知路由.
"""

from typing import Any, Generic, TypeVar

from sqlalchemy import text

from app.db import db
from app.db.handlers import TypeHandler
from app.schemas.base import CamelModel

M = TypeVar("M", bound=CamelModel)


class BaseRepository(Generic[M]):
    model: type[M]

    def _to_models(self, rows: list[Any]) -> list[M]:
        # 读方向转换: 构造模型时字段类型上的 BeforeValidator(handler.to_python) 生效
        return [self.model(**dict(r)) for r in rows]

    def _db_params(self, obj: CamelModel) -> dict:
        # 写方向转换: 扫描字段元数据里绑定的 TypeHandler, 统一 to_db 后再绑参
        data = obj.model_dump()
        for name, field in self.model.model_fields.items():
            for meta in field.metadata:
                if isinstance(meta, TypeHandler):
                    data[name] = meta.to_db(data[name])
        return data

    def query(self, sql: str, params: dict | None = None) -> list[M]:
        with db.session() as sess:
            rows = sess.execute(text(sql), params or {}).mappings().all()
        return self._to_models(rows)

    def query_as(self, model: type[CamelModel], sql: str, params: dict | None = None) -> list:
        """join 等多表结果映射到独立行模型."""
        with db.session() as sess:
            rows = sess.execute(text(sql), params or {}).mappings().all()
        return [model(**dict(r)) for r in rows] # model 是类, 逐行构造

    def query_one(self, sql: str, params: dict | None = None) -> M | None:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def scalar(self, sql: str, params: dict | None = None) -> Any:
        with db.session() as sess:
            return sess.execute(text(sql), params or {}).scalar()

    def execute(self, sql: str, params: dict | None = None) -> int:
        with db.session() as sess:
            return sess.execute(text(sql), params or {}).rowcount