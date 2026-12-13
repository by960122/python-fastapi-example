"""跨业务公共 schema: 统一返回体 ApiResponse/R 与分页 PageResponse, 均为 Pydantic 泛型模型.

参数化后即具体类型, 可直接用作 FastAPI response_model:
    R[SysJob] / R[list[SysJob]] / PageResponse[SysJob] / R[None]
"""

from typing import Generic, TypeVar

from pydantic import computed_field

from app.schemas.base import CamelModel

T = TypeVar("T")


class ApiResponse(CamelModel, Generic[T]):
    code: int = 200
    message: str = "OK"
    data: T | None = None


class PageResponse(ApiResponse[list[T]], Generic[T]):
    """扁平分页返回体: 分页 meta 在外层, data 直接是内容数组.

    继承 ApiResponse[list[T]], 失败路径/R.fail 不受影响;
    没有名为 list 的字段, 不存在遮蔽内置 list 的问题.
    """

    total: int = 0
    page_num: int = 1
    page_size: int = 10

    @computed_field
    @property
    def pages(self) -> int:
        # 总页数 = ceil(total/page_size), 整数运算避免浮点误差
        return (self.total + self.page_size - 1) // self.page_size if self.page_size > 0 else 0


class R(ApiResponse[T], Generic[T]):
    """Controller 层统一返回入口, 对应 Java 的 R.ok()/R.fail().

    注意: cls 是未参数化的 R, 此处 data 按 Any 宽松校验;
    真正的类型把关在 router 声明的 response_model=R[X], FastAPI 出口会再校验一次.
    """

    # Python 3.14+ (PEP 649) 注解延迟求值, 类体内可直接引用尚未绑定完成的自身类名;
    # 3.13 及以下须加引号作前向引用, 或文件头 from __future__ import annotations
    @classmethod
    def ok(cls, data: T | None = None) -> R[T]:
        return cls(code=200, message="OK", data=data)

    @classmethod
    def fail(cls, msg: str, code: int = 500) -> R[None]:
        return cls(code=code, message=msg, data=None)

    @classmethod
    def page(
        cls, items: list[T], total: int, page_num: int = 1, page_size: int = 10
    ) -> PageResponse[T]:
        return PageResponse[T](
            code=200,
            message="OK",
            data=items,
            total=total,
            page_num=page_num,
            page_size=page_size,
        )