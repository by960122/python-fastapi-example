import os
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import quote_plus

from pydantic import BaseModel, Field, model_validator
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    YamlConfigSettingsSource,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = PROJECT_ROOT / "config"
# APP_ENV 是操作系统环境变量(不是 uvicorn 启动参数), 在本模块导入时读取,
# 须在进程启动前设置: cmd 下 `set APP_ENV=prod && ...`, 或 IDEA 运行配置的 Environment variables.
# 不设置则用默认值, 加载 application.yaml + application-{默认值}.yaml
APP_ENV = os.getenv("APP_ENV", "dev")


class LoggingSettings(BaseModel):
    level: str = "INFO"
    path: str = "logs"
    file_name: str = "app.log"
    max_size_kb: int = Field(default=10, gt=0)
    backup_count: int = Field(default=10, ge=1)
    retention_days: int = Field(default=0, ge=0)
    format: Literal["text", "json"] = "text"
    compress: bool = True

    @property
    def log_dir(self) -> Path:
        p = Path(self.path)
        return p if p.is_absolute() else PROJECT_ROOT / p


class MysqlNodeSettings(BaseModel):
    """单个 MySQL 数据源节点, 配置键即数据源名(mysql.master / mysql.slave / ...)."""

    host: str = "127.0.0.1"
    port: int = 3306
    user: str = "root"
    password: str = ""
    database: str = ""
    pool_size: int = 5
    max_overflow: int = 10
    pool_recycle: int = 3600
    pool_timeout: int = 30
    connect_timeout: int = 3
    # 直接指定完整 SQLAlchemy URL(测试/特殊场景), 设置后忽略上面的 host/port 等
    url: str | None = None

    def sqlalchemy_url(self) -> str:
        if self.url:
            return self.url
        return (
            f"mysql+pymysql://{quote_plus(self.user)}:{quote_plus(self.password)}"
            f"@{self.host}:{self.port}/{self.database}?charset=utf8mb4"
        )


class MysqlSettings(BaseModel):
    """MySQL 集群配置: 未知键一律视为数据源节点, 故 yaml 可直接写 mysql.master/slave."""

    primary: str = "master"
    ping_interval: float = Field(default=5.0, gt=0)
    ping_timeout: float = Field(default=2.0, gt=0)
    nodes: dict[str, MysqlNodeSettings] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def _split_nodes(cls, data: object) -> object:
        if not isinstance(data, dict):
            return data
        known = {"primary", "ping_interval", "ping_timeout", "nodes"}
        nodes = {k: v for k, v in data.items() if k not in known}
        rest = {k: v for k, v in data.items() if k in known}
        if nodes:
            rest["nodes"] = {**rest.get("nodes", {}), **nodes}
        return rest


class SchedulerSettings(BaseModel):
    """动态定时任务: sys_job 拉取周期与执行锁参数."""

    refresh_interval: float = Field(default=10.0, gt=0)
    lock_at_most_for: float = Field(default=60.0, gt=0)


class Settings(BaseSettings):
    # 环境变量嵌套覆盖用双下划线, 如 LOGGING__LEVEL=DEBUG
    model_config = SettingsConfigDict(env_nested_delimiter="__", extra="ignore")

    app_name: str = "python-fastapi-example"
    env: str = Field(default=APP_ENV, validation_alias="APP_ENV")
    logging: LoggingSettings = LoggingSettings()
    mysql: MysqlSettings = MysqlSettings()
    scheduler: SchedulerSettings = SchedulerSettings()

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """pydantic-settings 钩子: Settings() 实例化时框架调用, 决定配置来源与优先级.

        返回元组越靠前优先级越高(与 Spring Boot 一致):
        构造参数 > 环境变量 > YAML(profile > 公共) > .env > secrets 目录.
        默认来源里没有 YAML, 重写本方法就是为了把 YAML 源插到环境变量之下.
        """
        # 列表顺序有意义: YamlConfigSettingsSource 按序加载, 后面的文件覆盖前面的,
        # 所以公共配置在前、profile 在后; if f.exists() 容错——
        # APP_ENV 指向不存在的 profile 时只加载公共配置, 不报错
        yaml_files = [
            f
            for f in (
                CONFIG_DIR / "application.yaml",
                CONFIG_DIR / f"application-{APP_ENV}.yaml",
            )
            if f.exists()
        ]
        # deep_merge=True: 递归合并嵌套字典, profile 只覆盖声明的键(如 logging.level),
        # 其余(logging.max_size_kb 等)继承公共配置; 不开启则 profile 的 logging 整块替换
        return (
            init_settings,
            env_settings,
            YamlConfigSettingsSource(settings_cls, yaml_file=yaml_files, deep_merge=True),
            dotenv_settings,
            file_secret_settings,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()