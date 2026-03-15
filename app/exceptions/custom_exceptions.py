"""
自定义异常类
"""

class DocCleaningException(Exception):
    """文档清理基础异常"""
    def __init__(self, message: str, error_code: str = None, details: dict = None):
        self.message = message
        self.error_code = error_code or "DOC_CLEANING_ERROR"
        self.details = details or {}
        super().__init__(self.message)

class FileValidationException(DocCleaningException):
    """文件验证异常（包含格式不支持等情况）"""
    def __init__(self, message: str, filename: str = None, file_size: int = None, format_name: str = None, work_mode: str = None):
        super().__init__(
            message=message,
            error_code="FILE_VALIDATION_ERROR",
            details={"filename": filename, "file_size": file_size, "format_name": format_name, "work_mode": work_mode}
        )

class UnsupportedFormatError(FileValidationException):
    """不支持的文件格式异常（继承自FileValidationException以保持兼容性）"""
    def __init__(self, format_name: str, work_mode: str, reason: str = None):
        # 只对特殊情况给出针对性建议
        if reason == "扫描件PDF":
            message = f"当前文件是扫描版PDF，'{work_mode}' 模式无法处理。建议使用 'ocr' 或 'auto' 模式。"
        elif work_mode == "rule" and format_name in [".jpg", ".jpeg", ".png"]:
            message = f"'{work_mode}' 模式不支持图片格式 '{format_name}'。建议使用 'ocr' 或 'auto' 模式。"
        else:
            # 通用错误消息，不给出可能误导的建议
            message = f"'{work_mode}' 模式不支持文件格式 '{format_name}'"

        super().__init__(
            message=message,
            format_name=format_name,
            work_mode=work_mode
        )



class TaskNotFoundException(DocCleaningException):
    """任务未找到异常"""
    def __init__(self, task_id: str):
        super().__init__(
            message=f"任务未找到: {task_id}",
            error_code="TASK_NOT_FOUND",
            details={"task_id": task_id}
        )

class TaskTimeoutException(DocCleaningException):
    """任务超时异常"""
    def __init__(self, task_id: str, timeout_seconds: int):
        super().__init__(
            message=f"任务超时: {task_id}, 超时时间: {timeout_seconds}秒",
            error_code="TASK_TIMEOUT",
            details={"task_id": task_id, "timeout_seconds": timeout_seconds}
        )

class DatabaseException(DocCleaningException):
    """数据库异常"""
    def __init__(self, message: str, operation: str = None):
        super().__init__(
            message=message,
            error_code="DATABASE_ERROR",
            details={"operation": operation}
        )


