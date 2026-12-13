from app.db.handlers import CsvList
from app.schemas.base import CamelModel


class People(CamelModel):
    """mysql_master.people 行模型, 见 doc/init.sql."""

    id: int | None = None  # 插入前实例无 id
    username: str
    age: int = 0
    # DB 存逗号串 "a,b,c", 读回自动转 list, 写库自动转回逗号串
    roles: CsvList = []