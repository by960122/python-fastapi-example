from datetime import datetime

from app.schemas.base import CamelModel


class SysJob(CamelModel):
    """mysql_master.sys_job 行模型, 见 doc/init.sql."""

    id: int
    job_name: str
    cron: str
    enable: bool
    create_time: datetime
    update_time: datetime