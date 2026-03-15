"""
清洗任务数据模型
"""

from sqlalchemy import Column, String, Enum, Boolean, SmallInteger, Integer, Text, DateTime, Index
from sqlalchemy.sql import func
from datetime import datetime
import enum

from .base import Base

class WorkModeEnum(enum.Enum):
    """工作模式枚举"""
    rule = "rule"
    ocr = "ocr"
    auto = "auto"

class CleaningTask(Base):
    """文件清洗任务表"""
    __tablename__ = 'cleaning_tasks'

    id = Column(String(36), primary_key=True, comment='任务ID (UUID)')
    filename = Column(String(255), nullable=False, comment='原始文件名')
    work_mode = Column(Enum(WorkModeEnum), nullable=False, comment='工作模式')
    enable_cleaning = Column(Boolean, nullable=False, default=False, comment='是否启用清洗')
    enable_image_caption = Column(Boolean, nullable=False, default=False, comment='是否启用图片描述')
    status = Column(SmallInteger, nullable=False, default=0, comment='任务状态 0:pending, 1:processing, 2:completed, 3:failed, 4:timeout')
    progress = Column(SmallInteger, default=0, comment='处理进度 (0-100)')
    message = Column(Text, comment='状态消息')
    result_file_path = Column(Text, comment='结果文件路径(相对于NAS挂载点)')
    error_message = Column(Text, comment='错误信息')
    retry_count = Column(SmallInteger, default=0, comment='重试次数')
    max_retries = Column(SmallInteger, default=3, comment='最大重试次数')
    timeout_seconds = Column(Integer, default=300, comment='超时时间(秒)')
    processing_node = Column(String(100), comment='处理节点标识')
    created_at = Column(DateTime, default=func.now(), comment='创建时间')
    started_at = Column(DateTime, nullable=True, comment='开始处理时间')
    completed_at = Column(DateTime, nullable=True, comment='完成时间')
    expires_at = Column(DateTime, nullable=False, comment='任务过期时间')

    # 索引定义
    __table_args__ = (
        Index('idx_status_created', 'status', 'created_at'),
        Index('idx_expires_at', 'expires_at'),
        Index('idx_processing_node', 'processing_node', 'status'),
        {'mysql_engine': 'InnoDB', 'mysql_charset': 'utf8mb4', 'mysql_collate': 'utf8mb4_unicode_ci', 'comment': '文件清洗任务表'}
    )
    
    def to_dict(self) -> dict:
        """转换为字典格式"""
        return {
            'id': self.id,
            'filename': self.filename,
            'work_mode': self.work_mode.value if self.work_mode else None,
            'enable_cleaning': self.enable_cleaning,
            'status': self.status,
            'progress': self.progress,
            'message': self.message,
            'result_file_path': self.result_file_path,
            'error_message': self.error_message,
            'retry_count': self.retry_count,
            'max_retries': self.max_retries,
            'timeout_seconds': self.timeout_seconds,
            'processing_node': self.processing_node,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'started_at': self.started_at.isoformat() if self.started_at else None,
            'completed_at': self.completed_at.isoformat() if self.completed_at else None,
            'expires_at': self.expires_at.isoformat() if self.expires_at else None
        }
    
    def __repr__(self):
        return f"<CleaningTask(id='{self.id}', filename='{self.filename}', status={self.status})>"
