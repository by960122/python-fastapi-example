from sqlalchemy import text

from app.db import db
from app.models.people import People
from app.repositories.base import BaseRepository
from app.schemas.people import PeopleCreate, PeopleWithJob

_COLUMNS = "id, username, age, roles"


class PeopleRepository(BaseRepository[People]):
    model = People

    def list(self) -> list[People]:
        return self.query(f"SELECT {_COLUMNS} FROM people ORDER BY id")

    def get_by_id(self, people_id: int) -> People | None:
        return self.query_one(f"SELECT {_COLUMNS} FROM people WHERE id = :id", {"id": people_id})

    def insert(self, payload: PeopleCreate) -> People:
        # _db_params: roles 经 CsvListHandler.to_db 转回逗号串再绑参
        params = self._db_params(People(**payload.model_dump()))
        params.pop("id")
        with db.session() as sess:
            result = sess.execute(
                text(
                    """
                    insert into people (username, age, roles) 
                    values (:username, :age, :roles)
                    """
                ),
                params,
            )
            new_id = result.lastrowid
        return self.get_by_id(new_id)

    def list_with_job(self) -> list[PeopleWithJob]:
        """多表关联 demo: 原生 SQL join + 独立行模型, 无需 ORM 导航属性."""
        return self.query_as(
            PeopleWithJob,
            """
               select p.id, p.username, p.age, p.roles, j.job_name
               from people p left join sys_job j on j.job_name = p.username
               order by p.id
                """,
        )
