"""
异步API常量定义
"""

# 任务状态常量定义
TASK_STATUS = {
    'PENDING': 0,      # 任务已提交，等待处理
    'PROCESSING': 1,   # 任务正在处理中
    'COMPLETED': 2,    # 任务处理完成
    'FAILED': 3,       # 任务处理失败（超过最大重试次数）
    'TIMEOUT': 4,      # 任务执行超时
}

# 状态码到状态名的映射（用于数据库ENUM和API响应）
STATUS_NAMES = {
    0: 'pending',
    1: 'processing',
    2: 'completed',
    3: 'failed',
    4: 'timeout'
}

# STATUS_CODES 已删除 - 不再需要反向映射，直接使用STATUS_NAMES即可

# RocketMQ 主题配置
TOPICS = {
    'FILE_PROCESSING': 'doc_cleaning_file_processing',  # 文件处理主题
    'TASK_MONITORING': 'doc_cleaning_task_monitoring',  # 任务监控主题
    'DEAD_LETTER': 'doc_cleaning_dlq'                   # 死信队列
}

# RocketMQ 消息标签
TAGS = {
    'RULE_MODE': 'rule_processing',      # rule模式处理
    'OCR_MODE': 'ocr_processing',        # ocr模式处理
    'AUTO_MODE': 'auto_processing',      # auto模式处理
    'CLEANUP': 'cleanup_expired'         # 清理过期任务和临时目录
}

# RocketMQ 4.7.1 固定延迟级别（不可自定义）
ROCKETMQ_DELAY_LEVELS = {
    1: 1,      # 1s
    2: 5,      # 5s
    3: 10,     # 10s
    4: 30,     # 30s
    5: 60,     # 1m
    6: 120,    # 2m
    7: 180,    # 3m
    8: 240,    # 4m
    9: 300,    # 5m
    10: 360,   # 6m
    11: 420,   # 7m
    12: 480,   # 8m
    13: 540,   # 9m
    14: 600,   # 10m
    15: 1200,  # 20m
    16: 1800,  # 30m
    17: 3600,  # 1h
    18: 7200,  # 2h
}

# 错误码定义（向后兼容，建议使用API_RESPONSE_MESSAGES）
ERROR_CODES = {
    'TASK_NOT_FOUND': '任务不存在',
    'TASK_NOT_COMPLETED': '任务尚未完成',
    'RESULT_NOT_FOUND': '结果文件不存在',
    'RESULT_EXPIRED': '结果文件已过期或不存在',
    'FILE_TOO_LARGE': '文件过大',
    'INVALID_FILE_FORMAT': '不支持的文件格式',
    'PROCESSING_FAILED': '文件处理失败',
    'SYSTEM_ERROR': '系统内部错误',
    'INVALID_WORK_MODE': '无效的工作模式',
    'TASK_TIMEOUT': '任务执行超时',
    'MAX_RETRIES_EXCEEDED': '超过最大重试次数'
}

# 支持的文件格式
SUPPORTED_FILE_EXTENSIONS = {
    'pdf', 'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx', 
    'txt', 'md', 'jpg', 'jpeg', 'png', 'ofd'
}

# 文件大小限制（字节）
MAX_FILE_SIZE = 100 * 1024 * 1024  # 100MB

# DEFAULT_CONFIG 已删除 - 完全未使用，可安全删除

# Redis 键前缀
REDIS_KEYS = {
    'COMPLETED_TASK': 'completed_task:',
    'TASK_LOCK': 'lock:task:',
    'PROCESSED_MSG': 'processed:',
    'TASK_PROGRESS': 'progress:',
}

# 工作模式映射
WORK_MODE_MAPPING = {
    'rule': 'RULE_MODE',
    'ocr': 'OCR_MODE',
    'auto': 'AUTO_MODE'
}

# HTTP_STATUS 已删除 - 直接使用数字状态码，更简洁明了

# API响应消息映射
API_RESPONSE_MESSAGES = {
    200: "操作成功",
    400: "请求参数错误",
    404: "资源不存在",
    408: "请求超时",
    429: "请求过于频繁",
    500: "服务器内部错误",
    503: "服务不可用"
}

# TASK_STATUS_MESSAGES 已删除 - 与STATUS_NAMES功能重复且完全未使用
