from pydantic import Field, field_validator

from app.schemas.base import CamelModel


class SysJobCreate(CamelModel):
    job_name: str = Field(min_length=1, max_length=100, description="任务名, 唯一")
    cron: str = Field(max_length=100, description="Quartz cron 表达式, 6~7 段")
    enable: bool = Field(default=True, description="是否启用, 对应表 tinyint")

    @field_validator("cron")
    @classmethod
    def check_cron(cls, v: str) -> str:
        """Pydantic 框架自动调用, 方法名随意, 起作用的是装饰器声明的字段名.

        触发时机: 每次模型构造/校验时(SysJobCreate(**data)、model_validate、
        FastAPI 解析请求体). 默认 mode="after": 在类型校验之后执行, 收到的已是 str.
        抛 ValueError -> ValidationError -> FastAPI 返回 422.
        注意: 默认赋值不触发校验, 除非 model_config 开 validate_assignment=True.
        """
        if not 6 <= len(v.split()) <= 7:
            raise ValueError("cron 表达式须为 6~7 段, 如 '0/10 * * * * ?'")
        return v