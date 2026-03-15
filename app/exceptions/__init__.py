import time
import traceback

from app.core.logger import logger
from fastapi import HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .custom_exceptions import (
    DocCleaningException,
    FileValidationException,
    UnsupportedFormatError,
    TaskNotFoundException,
    TaskTimeoutException,
    DatabaseException
)


# 异常处理器已移至 app/async_app.py 中统一处理
# 保持此函数以维持向后兼容性，但不再使用
def setup_exceptions(app):
    """
    异常处理器设置函数（已废弃）
    异常处理器已统一在 app/async_app.py 中处理
    """
    pass

    # 捕获请求验证错误
    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ):
        err = exc.errors()
        logger.error(f"请求验证错误, 详情: {err}")
        return JSONResponse(
            status_code=422,
            content={
                "success": False,
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": f"请求参数验证失败: {err}",
                    "type": "VALIDATION_ERROR",
                    "details": {"validation_errors": err}
                },
                "data": None
            }
        )




def handle_database_error(operation: str):
    """数据库错误装饰器"""
    def decorator(func):
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except Exception as e:
                logger.error(f"数据库操作失败 [{operation}]: {str(e)}", exc_info=True)
                raise DatabaseException(f"数据库操作失败: {str(e)}", operation=operation)
        return wrapper
    return decorator


# 已删除的装饰器：handle_redis_error, handle_file_storage_error, handle_message_queue_error
# 这些装饰器依赖的异常类已被删除，统一使用 DocCleaningException 或其子类

__all__ = [
    'DocCleaningException',
    'FileValidationException',
    'UnsupportedFormatError',
    'TaskNotFoundException',
    'TaskTimeoutException',
    'DatabaseException',
    'setup_exceptions',
    'handle_database_error'
]
