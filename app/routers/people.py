from fastapi import APIRouter

from app.models.people import People
from app.schemas.common import R
from app.schemas.people import PeopleCreate, PeopleWithJob
from app.services import people_service

router = APIRouter(prefix="/people", tags=["people"])


@router.get("", response_model=R[list[People]], summary="查询 people(roles 自动转 list)")
def list_people() -> R[list[People]]:
    return R.ok(people_service.list_people())


# 静态路径须声明在 /{people_id} 之前, 否则被 int 路径参数拦截
@router.get("/with-job", response_model=R[list[PeopleWithJob]], summary="people join sys_job demo")
def list_with_job() -> R[list[PeopleWithJob]]:
    return R.ok(people_service.list_with_job())


@router.get("/{people_id}", response_model=R[People], summary="按 id 查询 people")
def get_people(people_id: int) -> R[People]:
    return R.ok(people_service.get_people(people_id))


@router.post("", response_model=R[People], summary="创建 people(roles 自动转逗号串落库)")
def create_people(payload: PeopleCreate) -> R[People]:
    return R.ok(people_service.create_people(payload))