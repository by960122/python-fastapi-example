import structlog

from app.core.exceptions import BizException
from app.models.people import People
from app.repositories.people_repository import PeopleRepository
from app.schemas.people import PeopleCreate, PeopleWithJob

logger = structlog.get_logger(__name__)

repo = PeopleRepository()


def list_people() -> list[People]:
    logger.info("query people")
    return repo.list()


def get_people(people_id: int) -> People:
    people = repo.get_by_id(people_id)
    if people is None:
        raise BizException(f"people 不存在: {people_id}", 404)
    return people


def create_people(payload: PeopleCreate) -> People:
    logger.info("create people", **payload.model_dump())
    result = repo.insert(payload)
    logger.info("create people done", people_id=result.id)
    return result


def list_with_job() -> list[PeopleWithJob]:
    logger.info("query people join sys_job")
    return repo.list_with_job()