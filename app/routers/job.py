from fastapi import APIRouter, Query

from app.models.sys_job import SysJob
from app.schemas.common import PageResponse, R
from app.schemas.job import SysJobCreate
from app.services import job_service

router = APIRouter(prefix="/jobs", tags=["sys-job"])


# sync def: PyMySQL 同步驱动, FastAPI 自动放线程池, 不阻塞事件循环
@router.get("", response_model=R[list[SysJob]], summary="查询任务列表")
def list_jobs(
    job_name: str | None = Query(default=None, alias="jobName", max_length=100),
) -> R[list[SysJob]]:
    return R.ok(job_service.list_jobs(job_name))


@router.get("/page", response_model=PageResponse[SysJob], summary="分页查询任务")
def page_jobs(
    page_num: int = Query(default=1, alias="pageNum", ge=1),
    page_size: int = Query(default=10, alias="pageSize", ge=1, le=100),
) -> PageResponse[SysJob]:
    return job_service.page_jobs(page_num, page_size)


@router.post("", response_model=R[SysJob], summary="创建任务")
def create_job(payload: SysJobCreate) -> R[SysJob]:
    return R.ok(job_service.create_job(payload))