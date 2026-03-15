"""
统一日志配置模块

使用Loguru提供统一的日志配置，确保所有日志都有时间戳和统一格式。
"""

import sys

from loguru import logger

# 移除默认的处理器
logger.remove()

# 定义统一的日志格式
LOG_FORMAT = "{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | {name}:{line} | {message}"

# 获取配置
try:
    from app.config import settings
    LOG_LEVEL = settings.log_level.upper()
    ENABLE_FILE_LOGGING = settings.enable_file_logging
except Exception:
    # 配置加载失败，使用默认值
    LOG_LEVEL = "DEBUG"
    ENABLE_FILE_LOGGING = True

# 添加控制台输出
logger.add(
    sys.stderr,
    format=LOG_FORMAT,
    level=LOG_LEVEL,
    colorize=True,
    backtrace=True,
    diagnose=True
)

# 添加文件输出（可选，通过配置控制）
if ENABLE_FILE_LOGGING:
    try:
        # 使用统一路径管理的日志目录
        log_file_path = f"{settings.unified_temp_path}/logs/app.log"

        # 确保日志目录存在
        import pathlib
        pathlib.Path(log_file_path).parent.mkdir(parents=True, exist_ok=True)

        logger.add(
            log_file_path,
            format=LOG_FORMAT,
            level=LOG_LEVEL,
            rotation="1000 MB",
            retention="30 days",
            compression="zip",
            backtrace=True,
            diagnose=True
        )
    except Exception:
        # 如果文件日志配置失败，只使用控制台输出
        pass

# 导出logger实例
__all__ = ['logger']