from pydantic import BaseSettings, Field
from typing import Optional, Dict


class Settings(BaseSettings):
    """
    应用程序配置类
    使用 Pydantic BaseSettings 自动从环境变量加载配置
    """

    # ==================== 文档清理器核心配置 ====================
    libreoffice_bin: str = Field(
        default=None,
        env="LIBREOFFICE_BIN",
        description="LibreOffice二进制文件路径，用于Office文档转PDF。必须配置此项才能处理Office文档"
    )
    image_location: bool = Field(
        default=True,
        env="IMAGE_LOCATION",
        description="是否在解析结果中保留图片位置信息和坐标"
    )
    remove_formula: bool = Field(
        default=False,
        env="REMOVE_FORMULA",
        description="是否移除文档中的数学公式内容"
    )

    # ==================== 临时目录清理配置 ====================
    temp_cleanup_hours: int = Field(
        default=24,
        env="TEMP_CLEANUP_HOURS",
        description="随机临时目录清理时间（小时），超过此时间的目录将被清理"
    )

    work_mode: str = Field(
        default="rule",
        description="默认工作模式：rule(规则解析)/ocr(OCR识别)/auto(自动选择)"
    )

    # ==================== 标题识别配置 ====================
    title_length_threshold: int = Field(
        default=35,
        env="TITLE_LENGTH_THRESHOLD",
        description="标题长度阈值，超过此长度的文本不会被识别为标题"
    )





    # ==================== OCR模型配置 ====================
    ocr_model_url: str = Field(
        default=None,
        env='OCR_MODEL_URL',
        description="OCR模型服务地址，支持OpenAI协议的VLM模型接口"
    )
    ocr_model_key: str = Field(
        default="dummy_key",
        env="OCR_MODEL_KEY",
        description="OCR模型API认证密钥"
    )

    # ==================== 异步API数据库配置 ====================
    mysql_host: str = Field(
        default="localhost",
        env="MYSQL_HOST",
        description="MySQL数据库服务器地址"
    )
    mysql_port: int = Field(
        default=3306,
        env="MYSQL_PORT",
        description="MySQL数据库端口号"
    )
    mysql_user: str = Field(
        default="root",
        env="MYSQL_USER",
        description="MySQL数据库用户名"
    )
    mysql_password: str = Field(
        default="password",
        env="MYSQL_PASSWORD",
        description="MySQL数据库密码"
    )
    mysql_database: str = Field(
        default="doc_cleaning",
        env="MYSQL_DATABASE",
        description="MySQL数据库名称"
    )
    mysql_charset: str = Field(
        default="utf8mb4",
        env="MYSQL_CHARSET",
        description="MySQL数据库字符集"
    )

    # ==================== Redis缓存配置 ====================
    redis_host: str = Field(
        default="localhost",
        env="REDIS_HOST",
        description="Redis服务器地址"
    )
    redis_port: int = Field(
        default=6379,
        env="REDIS_PORT",
        description="Redis服务器端口号"
    )
    redis_db: int = Field(
        default=0,
        env="REDIS_DB",
        description="Redis数据库索引号"
    )
    redis_password: Optional[str] = Field(
        default=None,
        env="REDIS_PASSWORD",
        description="Redis认证密码，可选"
    )
    redis_socket_timeout: int = Field(
        default=5,
        env="REDIS_SOCKET_TIMEOUT",
        description="Redis连接超时时间（秒）"
    )

    # ==================== RocketMQ消息队列配置 ====================
    rocketmq_name_server: str = Field(
        default="localhost:9876",
        env="ROCKETMQ_NAME_SERVER",
        description="RocketMQ NameServer地址"
    )
    rocketmq_producer_group: str = Field(
        default="doc_cleaning_producer_group",
        env="ROCKETMQ_PRODUCER_GROUP",
        description="RocketMQ生产者组名称"
    )
    rocketmq_consumer_group: str = Field(
        default="doc_cleaning_consumer_group",
        env="ROCKETMQ_CONSUMER_GROUP",
        description="RocketMQ消费者组名称"
    )
    rocketmq_max_reconsume_times: int = Field(
        default=3,
        env="ROCKETMQ_MAX_RECONSUME_TIMES",
        description="RocketMQ消息最大重试消费次数"
    )
    rocketmq_access_key: str = Field(
        default="",
        env="ROCKETMQ_ACCESS_KEY",
        description="RocketMQ ACL认证Access Key，如果为空则不启用ACL认证"
    )
    rocketmq_secret_key: str = Field(
        default="",
        env="ROCKETMQ_SECRET_KEY",
        description="RocketMQ ACL认证Secret Key"
    )
    rocketmq_auth_channel: str = Field(
        default="",
        env="ROCKETMQ_AUTH_CHANNEL",
        description="RocketMQ ACL认证通道，通常为空字符串"
    )

    # ==================== 异步任务处理配置 ====================
    max_concurrent_tasks: int = Field(
        default=4,
        env="MAX_CONCURRENT_TASKS",
        description="最大并发处理任务数量"
    )
    default_task_timeout: int = Field(
        default=900,
        env="DEFAULT_TASK_TIMEOUT",
        description="默认任务超时时间（秒），其他超时基于此值动态计算"
    )
    default_max_retries: int = Field(
        default=3,
        env="DEFAULT_MAX_RETRIES",
        description="任务失败时的默认最大重试次数"
    )

    # ==================== PDF处理进程池配置 ====================
    pdf_pool_max_workers: int = Field(
        default=4,
        env="PDF_POOL_MAX_WORKERS",
        description="PDF处理进程池最大工作进程数，建议设置为CPU核心数的一半"
    )
    pdf_pool_maxtasksperchild: int = Field(
        default=20,
        env="PDF_POOL_MAXTASKSPERCHILD",
        description="每个PDF处理进程最大任务数，超过后重启进程防止内存泄漏"
    )

    # ==================== 文件存储配置 ====================
    # 存储类型选择
    storage_type: str = Field(
        default="nas",
        env="STORAGE_TYPE",
        description="存储类型：nas(本地存储) 或 oss(对象存储)"
    )

    # 统一文件存储路径配置
    unified_temp_path: str = Field(
        default="/mnt/unified-temp",
        env="UNIFIED_TEMP_PATH",
        description="统一文件存储路径，用于所有类型的文件管理（临时文件和结果文件）"
    )

    # OSS存储配置
    oss_endpoint: str = Field(
        default="",
        env="OSS_ENDPOINT",
        description="OSS服务端点地址，如：https://oss-cn-hangzhou.aliyuncs.com"
    )
    oss_access_key_id: str = Field(
        default="",
        env="OSS_ACCESS_KEY_ID",
        description="OSS访问密钥ID"
    )
    oss_access_key_secret: str = Field(
        default="",
        env="OSS_ACCESS_KEY_SECRET",
        description="OSS访问密钥Secret"
    )
    oss_bucket_name: str = Field(
        default="",
        env="OSS_BUCKET_NAME",
        description="OSS存储桶名称"
    )
    oss_bid: str = Field(
        default="default",
        env="OSS_BID",
        description="OSS bucket下的业务目录标识"
    )


    # ==================== 文件上传限制配置 ====================
    max_file_size: int = Field(
        default=100*1024*1024,
        env="MAX_FILE_SIZE",
        description="单个文件上传大小限制（字节），默认100MB"
    )

    # ==================== 图片处理配置 ====================
    # OSS预签名URL配置
    oss_presigned_url_expires: int = Field(
        default=3600,
        env="OSS_PRESIGNED_URL_EXPIRES",
        description="OSS预签名URL过期时间（秒），默认1小时"
    )

    # VLM模型配置
    vlm_api_url: str = Field(
        default="",
        env="VLM_API_URL",
        description="VLM模型API地址"
    )
    vlm_api_key: str = Field(
        default="",
        env="VLM_API_KEY",
        description="VLM模型API密钥"
    )
    vlm_model_code: str = Field(
        default="",
        env="VLM_MODEL_CODE",
        description="VLM模型代码"
    )
    vlm_prompt_text: str = Field(
        default="请详细描述这张图片的内容，包括图片中的文字、图表、数据等信息：",
        env="VLM_PROMPT_TEXT",
        description="VLM模型提示词"
    )

    # VLM并发配置
    vlm_max_workers: int = Field(
        default=10,
        env="VLM_MAX_WORKERS",
        description="VLM并发处理最大工作线程数"
    )
    vlm_request_timeout: int = Field(
        default=120,
        env="VLM_REQUEST_TIMEOUT",
        description="VLM请求超时时间（秒），建议60-180秒"
    )
    
    # VLM分辨率过滤配置
    vlm_min_image_width: int = Field(
        default=100,
        env="VLM_MIN_IMAGE_WIDTH",
        description="VLM处理的最小图片宽度（像素），小于此值的图片将跳过VLM调用"
    )
    vlm_min_image_height: int = Field(
        default=100,
        env="VLM_MIN_IMAGE_HEIGHT",
        description="VLM处理的最小图片高度（像素），小于此值的图片将跳过VLM调用"
    )
    vlm_resolution_filter_enabled: bool = Field(
        default=True,
        env="VLM_RESOLUTION_FILTER_ENABLED",
        description="是否启用VLM分辨率过滤，启用后小分辨率图片（如二维码）将跳过VLM处理"
    )

    # ==================== 日志配置 ====================
    enable_file_logging: bool = Field(
        default=True,
        env="ENABLE_FILE_LOGGING",
        description="是否启用日志文件记录，false时仅输出到控制台"
    )
    log_level: str = Field(
        default="DEBUG",
        env="LOG_LEVEL",
        description="日志等级：DEBUG、INFO、WARNING、ERROR。DEBUG会显示敏感信息，生产环境建议使用INFO"
    )

    @staticmethod
    def calculate_timeouts(task_timeout: int) -> Dict[str, int]:
        """
        基于任务超时计算其他相关超时值
        
        Args:
            task_timeout: 任务级超时时间（秒）
        
        Returns:
            Dict[str, int]: 包含各种超时配置的字典
            
        Raises:
            ValueError: 当任务超时少于300秒时
        """
        if task_timeout < 300:
            raise ValueError("任务超时不能少于5分钟(300秒)")
        
        return {
            'task_timeout': task_timeout,
            'consumer_lock_timeout': task_timeout + 60,                    # 锁超时比任务超时多1分钟
            'pdf_pool_timeout': max(task_timeout - 120, 180),              # PDF处理比任务超时少2分钟，最少3分钟
            'vlm_request_timeout': 120,                                     # VLM单请求固定120秒
            'task_cache_ttl': max(task_timeout * 2, 86400)                 # 缓存至少是任务超时的2倍，最少24小时
        }

    @property
    def default_timeouts(self) -> Dict[str, int]:
        """获取基于默认任务超时的超时配置"""
        return self.calculate_timeouts(self.default_task_timeout)

    @property
    def database_url(self) -> str:
        """
        构建MySQL数据库连接URL

        Returns:
            str: SQLAlchemy格式的数据库连接字符串
        """
        return f"mysql+pymysql://{self.mysql_user}:{self.mysql_password}@{self.mysql_host}:{self.mysql_port}/{self.mysql_database}?charset={self.mysql_charset}"

    class Config:
        """Pydantic配置类"""
        env_file = [".env.client", ".env"]  # 优先读取.env.client，然后是.env


# 全局配置实例
settings = Settings()
print(f'========== ENV VAR -> {settings.Config.env_file} -> default value ==========')
