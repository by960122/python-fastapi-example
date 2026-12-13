"""MyBatis TypeHandler 思路: DB 存储类型 <-> Python 类型的双向转换器.

handler 实例作为 Annotated 元数据绑到字段类型上(见 CsvList),
Repository 层统一执行: 读方向构造模型时 to_python, 写方向绑参前 to_db.
"""

from typing import Annotated

from pydantic import BeforeValidator


class TypeHandler:
    """转换器基类: 默认恒等, 子类覆写需要转换的方向."""

    def to_python(self, value: object) -> object:
        return value

    def to_db(self, value: object) -> object:
        return value


class CsvListHandler(TypeHandler):
    """逗号分隔字符串 <-> list[str], 对应 people.roles 那类逗号存储列."""

    def to_python(self, value: object) -> object:
        if value is None:
            return []
        if isinstance(value, str):
            return [t.strip() for t in value.split(",") if t.strip()]
        return value

    def to_db(self, value: object) -> object:
        if isinstance(value, str):
            return value
        return ",".join(value or [])


CSV_LIST = CsvListHandler()

# 类型绑到字段: roles: CsvList; 元数据里的 handler 实例供 Repository 写方向扫描
CsvList = Annotated[list[str], CSV_LIST, BeforeValidator(CSV_LIST.to_python)]