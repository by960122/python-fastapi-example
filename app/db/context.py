"""数据源上下文: contextvar 实现协程/线程隔离的当前节点选择.

外层默认不指定数据源: DatabaseContext.current() 按健康状态自动解析;
需要定向时用 with DatabaseContext.use("slave"): 覆盖, 退出自动还原.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from app.core.exceptions import BizException
from app.db import db

_current: ContextVar[str | None] = ContextVar("mysql_node", default=None)


class DatabaseContext:
    @staticmethod
    @contextmanager
    def use(name: str) -> Iterator[None]:
        if name not in db.names:
            raise BizException(f"未注册的数据源: {name}", 500)
        token = _current.set(name)
        try:
            yield
        finally:
            _current.reset(token)

    @staticmethod
    def current() -> str:
        """解析当前数据源名: 上下文覆盖优先, 否则 primary 优先的健康感知路由."""
        return db.pick(_current.get())