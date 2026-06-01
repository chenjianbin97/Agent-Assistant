"""
arq 任务队列连接池管理。

提供全局 Redis 连接池，供 API 层投递后台任务。
"""
from arq import create_pool
from arq.connections import RedisSettings
from core.config import get_settings
from core.logging import log

settings = get_settings()
_arq_pool = None


async def get_arq_pool():
    """获取或创建 arq Redis 连接池（全局单例）。"""
    global _arq_pool
    if _arq_pool is None:
        _arq_pool = await create_pool(RedisSettings.from_dsn(settings.redis_url))
        log.info("[arq] Redis 连接池已创建")
    return _arq_pool


async def close_arq_pool():
    """关闭 arq Redis 连接池。"""
    global _arq_pool
    if _arq_pool is not None:
        await _arq_pool.close()
        _arq_pool = None
        log.info("[arq] Redis 连接池已关闭")
