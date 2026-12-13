"""MySQL 主备数据源框架入口: 全局单例 db, 装配时由 lifespan 启动探活循环."""

from app.core.config import get_settings
from app.db.manager import DatabaseManager

db = DatabaseManager(get_settings().mysql)

__all__ = ["db", "DatabaseManager"]