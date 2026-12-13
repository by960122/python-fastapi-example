"""基于 APScheduler 的动态定时任务: 固定周期拉取 sys_job, 对账本地调度.

新增行 -> 注册; enable=0 或行被删 -> 移除; cron 变化 -> 重建 trigger.
执行体暂以一行日志代替真实业务; 执行前经 shedlock 抢分布式锁,
多实例部署时同一任务同一触发点只有一个实例真正执行.
"""

import re
from datetime import datetime

import structlog
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.core.config import SchedulerSettings, get_settings
from app.db.shedlock import shedlock
from app.repositories.sys_job_repository import SysJobRepository

logger = structlog.get_logger(__name__)

_REFRESH_JOB_ID = "__sys_job_refresh__"
_DOW_NUM = re.compile(r"\d+")


def _map_dow(field: str) -> str:
    """Quartz 星期 1=SUN..7=SAT -> APScheduler 0=MON..6=SUN.

    只映射纯数字/区间; */2 这类步长表达式起点语义不同, 原样透传.
    """
    parts = []
    for part in field.split(","):
        if "/" in part:
            parts.append(part)
        else:
            parts.append(_DOW_NUM.sub(lambda m: str((int(m.group()) - 2) % 7), part))
    return ",".join(parts)


def quartz_to_trigger(cron: str) -> CronTrigger:
    """Quartz 6~7 段 cron -> APScheduler CronTrigger, 不支持的写法抛 ValueError."""
    fields = cron.split()
    if not 6 <= len(fields) <= 7:
        raise ValueError("cron 表达式须为 6~7 段")
    second, minute, hour, dom, month, dow = fields[:6]
    year = fields[6] if len(fields) == 7 else None
    if any(c in dom for c in "LW") or any(c in dow for c in "LW#"):
        raise ValueError("暂不支持带 L/W/# 的 Quartz cron")
    return CronTrigger(
        second=second,
        minute=minute,
        hour=hour,
        day=dom.replace("?", "*"),
        month=month,
        day_of_week=_map_dow(dow.replace("?", "*")),
        year=year,
    )


class JobScheduler:
    def __init__(self, cfg: SchedulerSettings) -> None:
        self._cfg = cfg
        self._repo = SysJobRepository()
        self._scheduler = AsyncIOScheduler()
        self._crons: dict[int, str] = {}  # job_id -> 已注册的 cron, 用于识别变更

    def start(self) -> None:
        # refresh 是同步函数, APScheduler 放线程池跑, 不阻塞事件循环; 启动立即先拉一轮
        self._scheduler.add_job(
            self.refresh,
            "interval",
            seconds=self._cfg.refresh_interval,
            id=_REFRESH_JOB_ID,
            next_run_time=datetime.now(),
            max_instances=1,
            coalesce=True,
        )
        self._scheduler.start()
        logger.info("job scheduler started", refresh_interval=self._cfg.refresh_interval)

    def shutdown(self) -> None:
        self._scheduler.shutdown(wait=False)
        logger.info("job scheduler stopped")

    def refresh(self) -> None:
        try:
            jobs = self._repo.list()
        except Exception as e:
            logger.warning("sys_job refresh failed", error=str(e))
            return
        wanted: dict[int, str] = {}
        for job in jobs:
            if not job.enable:
                continue
            try:
                trigger = quartz_to_trigger(job.cron)
            except ValueError as e:
                logger.warning(
                    "invalid cron, skip",
                    job_id=job.id,
                    job_name=job.job_name,
                    cron=job.cron,
                    error=str(e),
                )
                continue
            wanted[job.id] = job.cron
            key = str(job.id)
            existing = self._scheduler.get_job(key)
            if existing is None:
                self._scheduler.add_job(
                    self._execute,
                    trigger=trigger,
                    id=key,
                    name=job.job_name,
                    args=[job.id, job.job_name],
                    max_instances=1,
                    coalesce=True,
                )
                logger.info("job scheduled", job_id=job.id, job_name=job.job_name, cron=job.cron)
            elif self._crons.get(job.id) != job.cron:
                existing.modify(trigger=trigger)
                logger.info("job refreshed", job_id=job.id, job_name=job.job_name, cron=job.cron)
        for job_id in self._crons.keys() - wanted.keys():
            self._scheduler.remove_job(str(job_id))
            logger.info("job unscheduled", job_id=job_id)
        self._crons = wanted

    def _execute(self, job_id: int, job_name: str) -> None:
        # 锁名用 job_id: job_name 最长 100, 超出 shedlock.name 的 64
        with shedlock(f"sys_job:{job_id}", self._cfg.lock_at_most_for) as acquired:
            if not acquired:
                logger.info("job skipped, lock held by another instance", job_id=job_id, job_name=job_name)
                return
            # 此处模拟打印,实际替换为真实业务逻辑
            logger.info("job executed", job_id=job_id, job_name=job_name)


job_scheduler = JobScheduler(get_settings().scheduler)
