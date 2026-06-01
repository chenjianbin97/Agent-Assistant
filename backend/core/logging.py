"""
Logging configuration using Loguru.
"""
import sys
import os
from loguru import logger
from .config import get_settings


def setup_logging():
    """Configure logging with Loguru."""
    settings = get_settings()

    # Remove default handler
    logger.remove()

    # Set initial extra values for trace context
    logger.configure(extra={"trace_id": "-", "span_id": "-"})

    # Console handler (输出到 stderr，避免污染 stdio 模式的 JSON-RPC 通道)
    logger.add(
        sys.stderr,
        level=settings.log_level,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{extra[trace_id]}</cyan>:<cyan>{extra[span_id]}</cyan> | <level>{message}</level>",
        colorize=True,
    )

    # File handler
    log_dir = os.path.dirname(settings.log_file)
    if log_dir and not os.path.exists(log_dir):
        os.makedirs(log_dir, exist_ok=True)

    logger.add(
        settings.log_file,
        level=settings.log_level,
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {extra[trace_id]}:{extra[span_id]} | {name}:{function}:{line} - {message}",
        rotation="10 MB",
        retention="30 days",
        compression="zip",
    )

    return logger


# Global logger instance
log = setup_logging()
