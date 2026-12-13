"""分布式锁: 复用 shedlock 表(见 doc/init.sql), 语义对齐 Java ShedLock.

抢锁: 先 UPDATE 已过期的行, 无行可改则 INSERT, 主键冲突即他人持锁;
解锁: 只把本实例持有且未过期的行 lock_until 提前到当前时间, 不动他人的锁.
lock_at_most_for 兜底: 持锁实例宕机后锁到期自动失效, 不会死锁.
DB 异常按未抢到处理(跳过本次执行), 不阻断业务.
"""

import os
import socket
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta

import structlog
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.db import db
from app.db.manager import DatabaseUnavailableError

logger = structlog.get_logger(__name__)

_LOCKED_BY = f"{socket.gethostname()}:{os.getpid()}"


def _acquire(name: str, lock_at_most_for: float) -> bool:
    now = datetime.now()
    params = {
        "name": name,
        "now": now,
        "until": now + timedelta(seconds=lock_at_most_for),
        "by": _LOCKED_BY,
    }
    with db.session() as sess:
        updated = sess.execute(
            text(
                """
                update shedlock set lock_until = :until, locked_at = :now, locked_by = :by 
                where name = :name and lock_until <= :now
                """
            ),
            params,
        ).rowcount
        if updated:
            return True
        try:
            sess.execute(
                text(
                    """
                    insert into shedlock (name, lock_until, locked_at, locked_by) 
                    values (:name, :until, :now, :by)
                    """
                ),
                params,
            )
            sess.flush()
            return True
        except IntegrityError:
            # 行存在但未过期(他人持锁), 或并发 INSERT 竞争失败
            sess.rollback()
            return False


def _release(name: str) -> None:
    now = datetime.now()
    with db.session() as sess:
        sess.execute(
            text(
                """
                update shedlock set lock_until = :now 
                where name = :name and locked_by = :by and lock_until > :now 
                """
            ),
            {"name": name, "now": now, "by": _LOCKED_BY},
        )


@contextmanager
def shedlock(name: str, lock_at_most_for: float) -> Iterator[bool]:
    """with shedlock("sys_job:1", 60) as acquired: 拿到锁才执行."""
    try:
        acquired = _acquire(name, lock_at_most_for)
    except (SQLAlchemyError, DatabaseUnavailableError) as e:
        logger.warning("shedlock acquire failed", name=name, error=str(e))
        acquired = False
    try:
        yield acquired
    finally:
        if acquired:
            try:
                _release(name)
            except (SQLAlchemyError, DatabaseUnavailableError) as e:
                logger.warning("shedlock release failed", name=name, error=str(e))
