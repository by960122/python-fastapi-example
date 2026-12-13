"""MySQL 主备数据源管理: 注册 engine、ping 探活、健康感知路由与故障切换.

PyMySQL 是同步驱动, 探活循环用 asyncio.to_thread 放到线程池跑;
engine 开 pool_pre_ping, 池内陈旧连接在 checkout 时也会自检.
"""

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime

import structlog
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import InterfaceError, OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import MysqlNodeSettings, MysqlSettings
from app.core.exceptions import BizException

logger = structlog.get_logger(__name__)


class DatabaseUnavailableError(BizException):
    """所有节点均不可用, 全局 handler 转 HTTP 503."""

    def __init__(self) -> None:
        super().__init__("无可用 MySQL 数据源节点", 503)


@dataclass
class NodeState:
    name: str
    engine: Engine
    healthy: bool = False
    last_ping: datetime | None = None
    last_error: str | None = None


class DatabaseManager:
    def __init__(self, cfg: MysqlSettings) -> None:
        self._cfg = cfg
        self._nodes: dict[str, NodeState] = {}
        for name, node in cfg.nodes.items():
            self.register(name, node)

    @property
    def names(self) -> list[str]:
        return list(self._nodes)

    def register(self, name: str, node: MysqlNodeSettings) -> None:
        url = node.sqlalchemy_url()
        kwargs: dict = {"pool_pre_ping": True, "pool_recycle": node.pool_recycle}
        # 池容量参数仅 mysql(QueuePool) 支持; sqlite 等测试替身用默认池
        if url.startswith("mysql"):
            kwargs.update(
                pool_size=node.pool_size,
                max_overflow=node.max_overflow,
                pool_timeout=node.pool_timeout,
                connect_args={"connect_timeout": node.connect_timeout},
            )
        engine = create_engine(url, **kwargs)
        self._nodes[name] = NodeState(name=name, engine=engine)
        logger.info("mysql datasource registered", node=name, url=url.split("@")[-1])

    def ping(self, name: str) -> bool:
        """同步探活: SELECT 1. 成功/失败即时更新节点健康状态."""
        state = self._nodes[name]
        try:
            with state.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
        except SQLAlchemyError as e:
            state.healthy = False
            state.last_error = str(e.__cause__ or e)
            logger.warning("mysql ping failed", node=name, error=state.last_error)
            return False
        state.healthy = True
        state.last_ping = datetime.now()
        state.last_error = None
        return True

    def ping_all(self) -> None:
        for name in self._nodes:
            self.ping(name)

    def mark_down(self, name: str, error: str) -> None:
        state = self._nodes[name]
        state.healthy = False
        state.last_error = error
        logger.warning("mysql node marked down", node=name, error=error)

    def pick(self, preferred: str | None = None) -> str:
        """健康感知路由: 指定节点 -> primary -> 注册顺序, 取第一个健康节点.

        指定节点不健康时自动切换到其余健康节点(主备互切);
        全部不健康抛 DatabaseUnavailableError(503).
        """
        if preferred is not None and preferred not in self._nodes:
            raise BizException(f"未注册的数据源: {preferred}", 500)
        order = [preferred] if preferred else []
        order += [self._cfg.primary, *self._nodes]
        for name in dict.fromkeys(order):
            if name in self._nodes and self._nodes[name].healthy:
                if preferred and name != preferred:
                    logger.warning("mysql failover", from_node=preferred, to_node=name)
                return name
        raise DatabaseUnavailableError()

    def engine(self, name: str | None = None) -> Engine:
        return self._nodes[self.pick(name)].engine

    @contextmanager
    def session(self, name: str | None = None) -> Iterator[Session]:
        """unit-of-work: 正常退出 commit, 异常 rollback; 连接级错误即时标记节点下线."""
        node = self.pick(name)
        sess = Session(bind=self._nodes[node].engine, expire_on_commit=False)
        try:
            yield sess
            sess.commit()
        except (OperationalError, InterfaceError) as e:
            sess.rollback()
            self.mark_down(node, str(e.__cause__ or e))
            raise
        except Exception:
            sess.rollback()
            raise
        finally:
            sess.close()

    def snapshot(self) -> dict:
        return {
            name: {
                "healthy": s.healthy,
                "last_ping": s.last_ping.isoformat() if s.last_ping else None,
                "last_error": s.last_error,
            } # dict 模板
            for name, s in self._nodes.items()
        }

    async def health_loop(self) -> None:
        """后台探活循环, 由 lifespan 启动; 同步 ping 放线程池避免阻塞事件循环."""
        while True:
            await asyncio.to_thread(self.ping_all)
            await asyncio.sleep(self._cfg.ping_interval)

    def dispose_all(self) -> None:
        for state in self._nodes.values():
            state.engine.dispose()