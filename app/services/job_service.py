import structlog

from app.core.exceptions import BizException
from app.models.sys_job import SysJob
from app.repositories.sys_job_repository import SysJobRepository
from app.schemas.common import PageResponse, R
from app.schemas.job import SysJobCreate

# __name__ 是模块内置属性, 值为完整导入路径(此处为 "app.services.job_service"),
# 等价 Java 的 LoggerFactory.getLogger(JobService.class); 名字进入 LogRecord.name,
# renderer 取最后一段模拟 logback %logger{1}, 日志里显示为 [job_service:行号]
logger = structlog.get_logger(__name__)

repo = SysJobRepository()


def list_jobs(job_name: str | None) -> list[SysJob]:
    logger.info("query sys_job", job_name=job_name)
    jobs = repo.list(job_name)
    logger.info("query sys_job done", count=len(jobs))
    return jobs


def create_job(payload: SysJobCreate) -> SysJob:
    logger.info("create sys_job", **payload.model_dump())
    if repo.get_by_name(payload.job_name):
        raise BizException(f"job_name 已存在: {payload.job_name}", 409)
    result = repo.insert(payload)
    logger.info("create sys_job done", job_id=result.id)
    return result


def page_jobs(page_num: int, page_size: int) -> PageResponse[SysJob]:
    logger.info("page sys_job", page_num=page_num, page_size=page_size)
    rows, total = repo.page(page_num, page_size)
    return R.page(rows, total=total, page_num=page_num, page_size=page_size)