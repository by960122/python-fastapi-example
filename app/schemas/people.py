from pydantic import Field

from app.db.handlers import CsvList
from app.models.people import People
from app.schemas.base import CamelModel


class PeopleCreate(CamelModel):
    username: str = Field(min_length=1, max_length=100)
    age: int = Field(default=0, ge=0)
    # 入参 list 或逗号串皆可(CsvList 的 BeforeValidator); 出参恒为 list
    roles: CsvList = []


class PeopleWithJob(People):
    """join 结果行模型: people 全字段 + 关联的 sys_job.job_name."""

    job_name: str | None = None