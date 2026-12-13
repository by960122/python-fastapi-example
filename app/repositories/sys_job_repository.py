from sqlalchemy import text

from app.db import db
from app.models.sys_job import SysJob
from app.repositories.base import BaseRepository
from app.schemas.job import SysJobCreate

_COLUMNS = "id, job_name, cron, enable, create_time, update_time"


class SysJobRepository(BaseRepository[SysJob]):
    model = SysJob

    def list(self, job_name: str | None = None) -> list[SysJob]:
        sql = f"select {_COLUMNS} from sys_job"
        params: dict = {}
        if job_name:
            sql += " where job_name = :job_name"
            params["job_name"] = job_name
        return self.query(sql + " order by id", params)

    def page(self, page_num: int, page_size: int) -> tuple[list[SysJob], int]:
        total = self.scalar("select count(1) from sys_job")
        rows = self.query(
            f"select {_COLUMNS} from sys_job order by id limit :limit offset :offset",
            {"limit": page_size, "offset": (page_num - 1) * page_size},
        )
        return rows, total

    def get_by_id(self, job_id: int) -> SysJob | None:
        return self.query_one(f"select {_COLUMNS} from sys_job where id = :id", {"id": job_id})

    def get_by_name(self, job_name: str) -> SysJob | None:
        return self.query_one(
            f"select {_COLUMNS} from sys_job where job_name = :job_name", {"job_name": job_name}
        )

    def insert(self, payload: SysJobCreate) -> SysJob:
        with db.session() as sess:
            result = sess.execute(
                text(
                    "insert into sys_job (job_name, cron, enable) "
                    "values (:job_name, :cron, :enable)"
                ),
                {"job_name": payload.job_name, "cron": payload.cron, "enable": payload.enable},
            )
            new_id = result.lastrowid
        return self.get_by_id(new_id)