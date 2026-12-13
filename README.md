# python-fastapi-example

基于 FastAPI 的后端样例工程，用 Spring Boot 的思路组织 Python 代码：分层架构、DTO 驼峰转换、字段校验、统一返回体、全局异常处理、统一日志、YAML 多环境配置。

以 `doc/init.sql` 中 `mysql_master.sys_job` / `people` 表为例实现查询/创建/分页/join 接口：raw SQL（不用 ORM）+ Repository 层行映射 + MyBatis 式 TypeHandler 字段级转换。需配置真实 MySQL 凭据后接口才可用（无健康节点时返回 503 包装体）。

## 技术栈

| 组件 | 说明 |
| --- | --- |
| FastAPI + Uvicorn | Web 框架 / ASGI 服务器 |
| Pydantic v2 | DTO 定义、字段校验、驼峰别名 |
| pydantic-settings + PyYAML | 配置加载，多环境 profile |
| structlog + logging(标准库) | 统一日志，Java logback 风格输出 |
| SQLAlchemy 2.x + PyMySQL | MySQL 主备数据源框架（同步驱动） |
| APScheduler 3.x | 动态定时任务（周期拉表对账 + cron 触发） |

## 工程结构

```
├── main.py                     # 入口, 保持 `uvicorn main:app` 可用
├── requirements.txt
├── config/
│   ├── application.yaml        # 公共配置(所有环境共享)
│   ├── application-dev.yaml    # dev 环境(默认): DEBUG + text
│   └── application-prod.yaml   # prod 环境: INFO + json + 保留7天
├── doc/init.sql                # 表结构参考(sys_job)
└── app/
    ├── main.py                 # FastAPI 装配 + lifespan 启动/停止日志
    ├── core/
    │   ├── config.py           # Pydantic Settings + YAML 多环境
    │   ├── logging.py          # structlog + stdlib 统一日志
    │   └── exceptions.py       # BizException + 全局 exception_handler
    ├── schemas/                # 入参 DTO (对应 Java 的 DTO)
    │   ├── base.py             # CamelModel 公共基类
    │   ├── common.py           # ApiResponse/R/PageResponse 泛型返回体
    │   ├── job.py              # SysJobCreate
    │   └── people.py           # PeopleCreate / PeopleWithJob(join 行模型)
    ├── models/                 # 表行模型(非 ORM): SysJob / People, 兼作 VO
    ├── db/                     # MySQL 主备数据源框架
    │   ├── manager.py          # DatabaseManager: 注册/ping 探活/健康路由/故障切换
    │   ├── context.py          # DatabaseContext: contextvar 当前节点解析
    │   ├── handlers.py         # TypeHandler/CsvListHandler: 字段级双向转换
    │   └── shedlock.py         # 分布式锁: 复用 shedlock 表, ShedLock 语义
    ├── repositories/           # Mapper/DAO 层: 原生 SQL + 行映射
    │   ├── base.py             # query/query_as/query_one/scalar/execute + handler 统一转换
    │   ├── sys_job_repository.py
    │   └── people_repository.py
    ├── routers/job.py          # Controller 层: GET /jobs、GET /jobs/page、POST /jobs
    ├── routers/people.py       # GET /people、GET /people/with-job、GET /people/{id}、POST /people
    ├── routers/db.py           # 数据源演示: GET /db/health、GET /db/ping
    └── services/               # Service 层: job_service / people_service / job_scheduler
```

分层对应关系：`routers` = Controller，`services` = Service，`repositories` = Mapper/DAO，`schemas` = 入参 DTO，`models` = 表行模型（本工程选 raw SQL 而非 ORM，行模型演示规模下兼作 VO），`core`/`db` = 基础设施。Python 侧不需要 interface/impl 抽象。

## 快速开始

```bash
# 已有 .venv (Python 3.15), 安装依赖
.venv\Scripts\python.exe -m pip install -r requirements.txt

# 启动(默认 dev 环境, 默认值见 app/core/config.py 的 APP_ENV)
.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000

# 指定 prod 环境
set APP_ENV=prod && .venv\Scripts\python.exe -m uvicorn main:app
```

- Swagger 文档: <http://127.0.0.1:8000/docs>
- IDEA HTTP Client 示例: `doc/test_main.http`

## 多环境配置

模仿 Spring profiles：`config/application.yaml`（公共）+ `config/application-{env}.yaml`（环境差异），由环境变量 `APP_ENV` 选择，默认 `dev`（`app/core/config.py` 中 `os.getenv("APP_ENV", "dev")`）。

优先级（与 Spring Boot 一致）：

```
环境变量 > application-{env}.yaml > application.yaml > 代码默认值
```

profile 文件只覆盖声明的键（deep merge），其余继承公共配置。环境变量嵌套覆盖用双下划线，如 `LOGGING__LEVEL=DEBUG`、`LOGGING__PATH=D:/logs`。

### 配置项

```yaml
app_name: python-fastapi-example

logging:
  level: INFO               # 日志级别
  path: logs                # 日志目录, 相对路径基于工程根目录
  file_name: app.log
  max_size_kb: 10           # 单文件大小上限, 超过即滚动
  backup_count: 10          # 滚动文件保留个数
  retention_days: 0         # 保留天数, 0=不启用(仅按个数保留)
  format: text              # text=Java风格文本, json=JSON行
  compress: true            # 滚动文件是否 gzip 压缩(.gz)

scheduler:                  # 动态定时任务(APScheduler)
  refresh_interval: 10      # sys_job 拉取周期(秒)
  lock_at_most_for: 60      # 任务执行分布式锁最长持有(秒)

mysql:                      # 键名即数据源名, 可任意增删
  primary: master
  ping_interval: 5
  ping_timeout: 2
  master:
    host: 127.0.0.1
    port: 3306
    user: root
    password: ""            # 敏感项用环境变量覆盖: MYSQL__MASTER__PASSWORD
    database: mysql_master
  slave:
    host: 127.0.0.1
    port: 3306
    user: root
    password: ""
    database: mysql_slave
```

## 日志

structlog 与标准库 logging 通过 `ProcessorFormatter` 走同一渲染出口，业务日志、uvicorn 日志格式完全一致。

文本格式移植 logback 的 `%d{yyyy-MM-dd HH:mm:ss.SSS}[%level][%thread][%logger{1}:%L] - %msg%n`：

```
2026-12-13 18:40:12.390[INFO][MainThread][job_service:29] - create sys_job done | job_id=3
```

- 结构化 kv 追加在消息后（`| job_id=3`），对应 Java 的 MDC 场景
- JSON 化：配置 `logging.format: json` 即切换；一行式写法 `structlog.processors.JSONRenderer(ensure_ascii=False)` 已注释在 `app/core/logging.py`
- 滚动：按大小（默认 10KB）滚动，`namer`/`rotator` 钩子实现 gzip 压缩（标准库 recipe，无第三方依赖），保留 10 个 `.gz`；`retention_days > 0` 时滚动顺带清理超期旧文件

业务代码用法：

```python
import structlog

logger = structlog.get_logger(__name__)
logger.info("create sys_job", job_name="syncOrder", tags=["order", "sync"])
```

## DTO 别名转换与校验

所有 DTO 继承 `CamelModel`（`app/schemas/base.py`），统一配置，无需逐字段写 `Field(alias=...)`：

```python
class CamelModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=AliasGenerator(validation_alias=to_camel),
        populate_by_name=True,
    )
```

- 入参：`jobName` / `job_name` 都接受（`validation_alias` 生成驼峰别名 + `populate_by_name` 放行本名）
- 出参：恒为下划线。`AliasGenerator` 只设置了 `validation_alias`、未设置 `serialization_alias`，序列化时即使 FastAPI 默认 `by_alias=True` 也回退到字段本名；若想让出参也是驼峰，改成 `AliasGenerator(alias=to_camel)` 即双向生效
- 校验：`job_name` 长度 1~100、`cron` 须为 6~7 段（Quartz），失败返回 422
- 数组转换：`people.roles` 声明为 `CsvList` 类型，DB 逗号串 `"a,b,c"` 读回自动转 `list[str]`，入参 list/逗号串皆可（见下文 TypeHandler）

## 统一返回体与全局异常

`app/schemas/common.py` 用 Pydantic 泛型模型封装统一返回体（对应 Java 的 `R<T>`）：

```python
class ApiResponse(CamelModel, Generic[T]):
    code: int = 200
    message: str = "OK"
    data: T | None = None

class PageResponse(ApiResponse[list[T]], Generic[T]):   # 扁平分页: meta 在外层, data 直接是数组
    total: int
    page_num: int
    page_size: int
    pages: int                        # computed_field, 由 total/page_size 算出

class R(ApiResponse[T], Generic[T]):
    @classmethod
    def ok(cls, data=None): ...
    @classmethod
    def fail(cls, msg, code=500): ...
    @classmethod
    def page(cls, items, total, page_num=1, page_size=10): ...   # 返回 PageResponse[T]
```

参数化后可直接作 `response_model`：`R[SysJob]`、`R[list[SysJob]]`、`PageResponse[SysJob]`、`R[None]`，OpenAPI 文档自动生成嵌套结构。

- 成功路径：router 显式 `return R.ok(data)`（不用 middleware 自动包装，避免弄坏 `/docs`、`/openapi.json`）
- 失败路径：`app/core/exceptions.py` 注册全局 `exception_handler`（对应 `@ControllerAdvice`），HTTP 状态码与 body 的 `code` 同步：

| 异常 | HTTP / code | 说明 |
| --- | --- | --- |
| `RequestValidationError` | 422 | 聚合所有字段错误拼成 message |
| `BizException(message, code)` | 自定义(如 409) | service 层主动抛的业务失败 |
| `HTTPException` | 原 status_code | 404 等框架异常 |
| `Exception` 兜底 | 500 | 堆栈进日志，响应只返回"内部错误" |
| `DatabaseUnavailableError` | 503 | 所有 MySQL 节点均不可用 |

## MySQL 主备数据源

`app/db/` 基于 SQLAlchemy 2.x + PyMySQL（同步驱动）实现多数据源框架：

- **配置**：`mysql.master/slave/...` 键名即数据源名，任意增删；集群级 `primary`（默认主节点）、`ping_interval`、`ping_timeout`。before-validator 把未知键归入 `nodes`，故 yaml 可直接平铺节点
- **注册**：`DatabaseManager` 启动时为每个节点建 engine（`mysql+pymysql`、`pool_pre_ping=True` 池内连接自检）；全局单例 `app.db.db`
- **探活**：lifespan 启动先同步 ping 一轮（`SELECT 1`），随后后台 asyncio 循环周期探活（`asyncio.to_thread` 跑同步 ping，不阻塞事件循环）；结果记入节点 `healthy/last_ping/last_error`
- **故障切换**：`pick()` 按"指定节点 → primary → 注册顺序"取第一个健康节点；指定节点不健康自动切到其余健康节点并打 failover 日志；全挂抛 `DatabaseUnavailableError`(503)。`session()` 内发生连接级错误（OperationalError/InterfaceError）即时标记该节点下线，下次 acquire 自动切换
- **透明路由**：`DatabaseContext.current()` 健康感知解析当前节点，外层无需指定；定向用 `with DatabaseContext.use("slave"):`（contextvar 实现，协程/线程隔离，退出自动还原）

业务代码用法（Repository 层封装后 service 更薄）：

```python
from app.repositories.sys_job_repository import SysJobRepository

repo = SysJobRepository()
jobs = repo.list(job_name="syncUser")          # 数据源透明路由, 无需指定
rows, total = repo.page(page_num=1, page_size=10)
```

注意：PyMySQL 是同步驱动，router 里涉及 DB 的接口写成 **sync def**（FastAPI 自动放线程池），或 async 接口内 `await asyncio.to_thread(...)`，避免阻塞事件循环。

演示接口：`GET /db/health`（各节点健康状态）、`GET /db/ping`（在当前解析节点执行 SELECT 1，返回节点名）。凭据未配置时节点探活失败，`/db/ping` 返回 503 包装体；配置真实凭据后可实测主备自动切换。

## Raw SQL Repository 与 TypeHandler

不用 ORM：小表关联直接写 SQL 更直观。`app/repositories/base.py` 直接接收 SQL 文本并做行映射：

```python
class BaseRepository(Generic[M]):
    model: type[M]                                  # 行模型
    def query(self, sql, params=None) -> list[M]:   # mappings().all() -> model(**row)
    def query_as(self, model, sql, params=None):    # join 结果映射到独立行模型
    def query_one / scalar / execute                # 单行 / 标量(COUNT) / 写操作 rowcount
```

**MyBatis 式 TypeHandler**（`app/db/handlers.py`）：转换器绑到字段类型上，Repository 层统一执行双向转换：

```python
class CsvListHandler(TypeHandler):                  # DB 逗号串 <-> list[str]
    def to_python(self, v): ...                     # "a,b,c" -> ["a","b","c"]
    def to_db(self, v): ...                         # ["a","b"] -> "a,b"

CsvList = Annotated[list[str], CSV_LIST, BeforeValidator(CSV_LIST.to_python)]

class People(CamelModel):
    roles: CsvList = []                             # 类型绑到字段
```

- 读方向：Repository 构造行模型时 `BeforeValidator` 调 `to_python`，出参恒为 list
- 写方向：`BaseRepository._db_params()` 扫描字段元数据里的 TypeHandler 实例，统一 `to_db` 后再绑参（list 落库为逗号串）
- 转换逻辑只存在于 handler 一处；新增转换器只需继承 TypeHandler + 定义 Annotated 别名

join demo（`people_repository.list_with_job`）：

```sql
SELECT p.id, p.username, p.age, p.roles, j.job_name
FROM people p LEFT JOIN sys_job j ON j.job_name = p.username
ORDER BY p.id
```

映射到 `PeopleWithJob(People)` 行模型，无需 ORM 导航属性。

## 动态定时任务（APScheduler + ShedLock）

`app/services/job_scheduler.py` 基于 APScheduler `AsyncIOScheduler`，固定周期（默认 10 秒，`scheduler.refresh_interval`）拉取 `sys_job` 全表，对账本地调度：

- 新增行且 `enable=1` -> 注册 cron 任务；`enable=0` 或行被删 -> 移除；cron 变化 -> 重建 trigger
- Quartz 6~7 段 cron 自动转 APScheduler `CronTrigger`：`?` -> `*`、星期 1=SUN..7=SAT 映射为 0=MON..6=SUN；暂不支持 L/W/#，非法 cron 打 warning 跳过
- 执行体暂以一行日志代替（`job executed | job_id=2 job_name=clearLog`），替换 `_execute` 里的 TODO 即接入真实业务
- refresh 与任务执行都是同步函数，APScheduler 放线程池跑，不阻塞事件循环；随 lifespan 启停，启动立即先拉一轮

**分布式锁**（`app/db/shedlock.py`）复用 `shedlock` 表（见 `doc/init.sql`），语义对齐 Java ShedLock：

- 执行前抢锁 `sys_job:{job_id}`：先 UPDATE 已过期行，无行可改则 INSERT，主键冲突即未抢到；多实例部署时同一任务同一触发点只有一个实例真正执行，其余打 `job skipped` 日志
- 执行完释放锁（`lock_until` 提前到当前时间，只动本实例持有的行）；`lock_at_most_for`（默认 60 秒）兜底，持锁实例宕机后锁到期自动失效
- DB 异常按未抢到处理，跳过本次执行，不阻断业务

```yaml
scheduler:
  refresh_interval: 10      # sys_job 拉取周期(秒)
  lock_at_most_for: 60      # 任务执行分布式锁最长持有(秒)
```

## 接口

### 查询任务列表

```
GET /jobs?jobName=syncUser     # jobName 可选, 按名称过滤
```

真实 SQL 查询 `sys_job` 表（`SELECT ... WHERE job_name = :job_name ORDER BY id`），统一包在 `R` 里：

```json
{
  "code": 200,
  "message": "OK",
  "data": [
    {
      "id": 1,
      "job_name": "syncUser",
      "cron": "0/10 * * * * ?",
      "enable": true,
      "create_time": "2026-12-13T12:49:36.291491",
      "update_time": "2026-12-13T12:49:36.291491"
    }
  ]
}
```

### 分页查询任务

```
GET /jobs/page?pageNum=1&pageSize=1
```

返回 `PageResponse[SysJob]`：`COUNT(*)` + `LIMIT :limit OFFSET :offset` 真实分页，meta 在外层，`data` 直接是内容数组：

```json
{
  "code": 200,
  "message": "OK",
  "total": 2,
  "page_num": 1,
  "page_size": 1,
  "pages": 2,
  "data": [
    {
      "id": 1,
      "job_name": "syncUser",
      "cron": "0/10 * * * * ?",
      "enable": true,
      "create_time": "2026-12-13T12:49:36.291491",
      "update_time": "2026-12-13T12:49:36.291491"
    }
  ]
}
```

`pages` 为总页数，由 `total/page_size` 向上取整自动算出（`computed_field`）。`PageResponse` 继承 `ApiResponse[list[T]]`，失败路径仍统一走 `R.fail`；扁平结构没有名为 `list` 的字段，不存在遮蔽内置 `list` 的问题。

### 创建任务

```
POST /jobs
Content-Type: application/json
```

驼峰入参：

```json
{
  "jobName": "syncOrder",
  "cron": "0/30 * * * * ?",
  "enable": 1
}
```

下划线入参（同样兼容）：

```json
{
  "job_name": "reportDaily",
  "cron": "0 0 2 * * ?",
  "enable": true
}
```

真实 `INSERT` 落库，`lastrowid` 回查返回 `R[SysJob]`，出参统一下划线。

失败示例：`cron` 段数不对 → HTTP 422 + `{"code":422,"message":"body.cron: ...","data":null}`；`jobName` 与库中任务重名 → HTTP 409 + `{"code":409,"message":"job_name 已存在: syncUser","data":null}`。

### people 演示（CsvListHandler + join）

```
GET  /people            # roles 从 DB 逗号串自动转 list
GET  /people/with-job   # people LEFT JOIN sys_job, 映射 PeopleWithJob
GET  /people/{id}       # 不存在 -> 404 包装体
POST /people            # roles 传 list 或逗号串皆可, 落库自动转逗号串
```

```json
{
  "username": "alice",
  "age": 20,
  "roles": ["admin", "ops"]
}
```

响应中 `roles` 恒为 list；DB 中存 `"admin,ops"`。更多请求示例见 `doc/test_main.http`。