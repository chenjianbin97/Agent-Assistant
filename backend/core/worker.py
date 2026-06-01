"""
arq Worker 配置模块。

定义 worker 启动配置和任务注册，替代 Celery。
启动命令: python -m arq core.worker.WorkerSettings
"""
from arq.connections import RedisSettings
from core.config import get_settings
from core.logging import log
from knowledge.document_tasks import process_document_task

settings = get_settings()


async def startup(ctx):
    """Worker 启动时的初始化。"""
    log.info("[arq] Worker 启动")


async def shutdown(ctx):
    """Worker 关闭时的清理。"""
    log.info("[arq] Worker 关闭")


class WorkerSettings:
    """arq Worker 配置类。"""

    redis_settings = RedisSettings.from_dsn(settings.redis_url)
    functions = [
        process_document_task,
    ]
    cron_jobs = []
    on_startup = startup
    on_shutdown = shutdown
    max_jobs = 5
    job_timeout = 3600
    keep_result = 3600
    poll_delay = 1.0
    queue_read_limit = 10
