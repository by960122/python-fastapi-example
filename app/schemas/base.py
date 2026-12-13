from pydantic import AliasGenerator, BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class CamelModel(BaseModel):
    """DTO 公共基类: 入参兼容驼峰/下划线, 出参统一下划线.

    model_config 是 Pydantic v2 约定的类属性(v1 是内部 class Config),
    由 BaseModel 元类在构建模型时读取; ConfigDict 本质是 TypedDict, 提供键名提示.
    配置对子类自动继承, 所以 DTO 只需继承本类.

    - AliasGenerator(validation_alias=to_camel): 只给"入参校验"生成驼峰别名
      (job_name -> jobName), 不设置 serialization_alias;
      序列化时即使 by_alias=True 也只会回退到字段本名, 所以出参恒为下划线.
      若想让出参也是驼峰, 改成 AliasGenerator(alias=to_camel) 即双向生效
    - populate_by_name=True: 默认有 validation_alias 就只认别名; 开启后字段本名
      也能入参, 所以 jobName / job_name 都接受
    """

    model_config = ConfigDict(
        alias_generator=AliasGenerator(validation_alias=to_camel),
        populate_by_name=True,
    )