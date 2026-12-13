"""structlog + 标准库 logging 统一日志.

所有日志(structlog 业务日志 / uvicorn 等第三方 stdlib 日志)都经过
structlog.stdlib.ProcessorFormatter 走同一个渲染出口, 保证格式一致.
"""

import gzip
import logging
import logging.handlers
import os
import shutil
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

import structlog

from app.core.config import LoggingSettings

_configured = False


def _format_time(created: float) -> str:
    # Java: %d{yyyy-MM-dd HH:mm:ss.SSS}, 毫秒用点号(logging 默认是逗号)
    dt = datetime.fromtimestamp(created)
    return f"{dt:%Y-%m-%d %H:%M:%S}.{dt.microsecond // 1000:03d}"


def _java_style_renderer(
    logger: Any, method_name: str, event_dict: dict[str, Any]
) -> str:
    """移植 logback 风格: %d{yyyy-MM-dd HH:mm:ss.SSS}[%level][%thread][%logger{1}:%L] - %msg%n"""
    # processors 链里不加 remove_processors_meta, 才能拿到原始 LogRecord
    record: logging.LogRecord | None = event_dict.pop("_record", None)
    event_dict.pop("_from_structlog", None)
    if record is not None:
        ts = _format_time(record.created)
        level = record.levelname
        thread = record.threadName
        name = record.name.rsplit(".", 1)[-1]  # %logger{1}: 只保留最后一段
        lineno = record.lineno
    else:
        ts = _format_time(time.time())
        level = method_name.upper()
        thread = "-"
        name = str(logger).rsplit(".", 1)[-1]
        lineno = 0
    msg = event_dict.pop("event", "")
    event_dict.pop("level", None)
    event_dict.pop("logger", None)
    # 结构化 kv 追加在消息后, 对应 Java 的 MDC 场景
    kv = " ".join(f"{k}={v}" for k, v in event_dict.items())
    line = f"{ts}[{level}][{thread}][{name}:{lineno}] - {msg}"
    return f"{line} | {kv}" if kv else line


def _json_renderer(
    logger: Any, method_name: str, event_dict: dict[str, Any]
) -> str:
    """JSON 行渲染: 从 LogRecord 补齐时间/级别/线程等字段后交给内置 JSONRenderer."""
    record: logging.LogRecord | None = event_dict.pop("_record", None)
    event_dict.pop("_from_structlog", None)
    if record is not None:
        event_dict["timestamp"] = _format_time(record.created)
        event_dict["level"] = record.levelname
        event_dict["thread"] = record.threadName
        event_dict["logger"] = record.name
        event_dict["lineno"] = record.lineno
    return structlog.processors.JSONRenderer(ensure_ascii=False)(
        logger, method_name, event_dict
    )


def _make_rotator(log_file: Path, cfg: LoggingSettings) -> Callable[[str, str], None]:
    """标准库滚动默认只是"改名", 通过 namer/rotator 两个钩子换成 gzip 压缩(官方 recipe).

    namer: 决定滚动后的文件名(追加 .gz); rotator: 执行实际的滚动动作.
    """

    def rotator(source: str, dest: str) -> None:
        if cfg.compress:
            with open(source, "rb") as sf, gzip.open(dest, "wb") as df:
                shutil.copyfileobj(sf, df)
            os.remove(source)
        else:
            os.replace(source, dest)
        # 按个数保留由 RotatingFileHandler.backup_count 负责;
        # 天数清理是可选的补充策略, 滚动时顺带删除超期的旧文件
        if cfg.retention_days > 0:
            cutoff = time.time() - cfg.retention_days * 86400
            for f in log_file.parent.glob(log_file.name + ".*"):
                if f.stat().st_mtime < cutoff:
                    f.unlink(missing_ok=True)

    return rotator


def setup_logging(cfg: LoggingSettings) -> None:
    """初始化统一日志. 思路: structlog 负责结构化收集, 标准库 logging 负责输出管道,
    两者在 ProcessorFormatter 汇合, 业务日志与 uvicorn 等第三方日志格式完全一致.

    链路: logger.info("msg", k=v) -> 事件字典过 processors 链 ->
    wrap_for_formatter 把字典塞进 LogRecord.msg(不渲染) -> stdlib handler ->
    ProcessorFormatter 取回字典并附加 _record -> renderer 渲染成最终字符串.
    """
    # 幂等保护: 防止重复初始化导致 handler 叠加(一条日志打多遍)
    global _configured
    if _configured:
        return
    _configured = True

    shared_processors: list[Any] = [
        structlog.contextvars.merge_contextvars,  # 合并协程上下文绑定的 kv, 类似 Java MDC
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.PositionalArgumentsFormatter(),  # 支持 log.info("hi %s", name)
        structlog.processors.StackInfoRenderer(),  # stack_info 转文本
        structlog.processors.format_exc_info,  # 异常堆栈转文本
        structlog.processors.UnicodeDecoder(),  # bytes 解码
    ]
    structlog.configure(
        processors=[
            *shared_processors,
            # 关键: 不在 structlog 侧渲染, 把事件字典交给 stdlib handler,
            # 级别过滤/handler/滚动全由标准库控制
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),  # 底层就是 logging.getLogger(name)
        wrapper_class=structlog.stdlib.BoundLogger,
        # 不缓存: 配置前已创建的 logger(如导入期日志)后续调用仍收敛到统一出口
        cache_logger_on_first_use=False,
    )

    renderer = _java_style_renderer if cfg.format == "text" else _json_renderer
    # JSON 化的一行写法(不需要 record 元数据时可直接替换 renderer):
    # formatter = structlog.stdlib.ProcessorFormatter(
    #     processor=structlog.processors.JSONRenderer(ensure_ascii=False),
    #     foreign_pre_chain=shared_processors,
    # )
    # processors 链不加 remove_processors_meta, renderer 才能拿到 _record(时间/线程/行号);
    # foreign_pre_chain: uvicorn 等直接调 stdlib logging 的日志, 先包装成同样的事件字典
    # 再走同一个 renderer, 保证格式统一
    formatter = structlog.stdlib.ProcessorFormatter(
        processors=[renderer],
        foreign_pre_chain=shared_processors,
    )

    console = logging.StreamHandler()
    console.setFormatter(formatter)

    log_dir = cfg.log_dir
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / cfg.file_name
    # 按大小滚动: 超过 maxBytes 触发, backupCount 按个数保留旧文件
    file_handler = logging.handlers.RotatingFileHandler(
        log_file,
        maxBytes=cfg.max_size_kb * 1024,
        backupCount=cfg.backup_count,
        encoding="utf-8",
    )
    if cfg.compress:
        file_handler.namer = lambda default_name: default_name + ".gz"
    file_handler.rotator = _make_rotator(log_file, cfg)
    file_handler.setFormatter(formatter)

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(console)
    root.addHandler(file_handler)
    root.setLevel(cfg.level.upper())

    # uvicorn 自带 handler 会绕过统一格式, 清掉后向 root 传播
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        lg = logging.getLogger(name)
        lg.handlers.clear()
        lg.propagate = True