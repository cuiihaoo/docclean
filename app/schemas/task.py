"""
任务相关数据模型
"""

from typing import Optional
from datetime import datetime
from pydantic import BaseModel, Field, validator

class TaskSubmitRequest(BaseModel):
    """任务提交请求模型"""
    work_mode: str = Field(default="rule", description="工作模式: rule/ocr/auto")
    enable_cleaning: bool = Field(default=False, description="是否启用清洗模式")
    timeout_seconds: int = Field(default=300, description="任务超时时间(秒)")
    max_retries: int = Field(default=3, description="最大重试次数")
    
    @validator('work_mode')
    def validate_work_mode(cls, v):
        if v not in ['rule', 'ocr', 'auto']:
            raise ValueError('work_mode must be one of: rule, ocr, auto')
        return v
    
    @validator('timeout_seconds')
    def validate_timeout(cls, v):
        if v < 30 or v > 3600:
            raise ValueError('timeout_seconds must be between 30 and 3600')
        return v
    
    @validator('max_retries')
    def validate_retries(cls, v):
        if v < 0 or v > 10:
            raise ValueError('max_retries must be between 0 and 10')
        return v

class TaskStatusResponse(BaseModel):
    """任务状态响应模型"""
    task_id: str
    status: int
    status_name: str
    progress: int = 0
    current_page: int = 0
    total_pages: int = 0
    message: Optional[str] = None
    filename: str
    work_mode: str
    enable_cleaning: bool
    enable_image_caption: bool = False
    retry_count: int = 0
    created_at: str
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    error_message: Optional[str] = None

class FileProcessingMessage(BaseModel):
    """文件处理消息模型"""
    task_id: str
    filename: str
    file_content_path: str
    work_mode: str
    enable_cleaning: bool
    timeout_seconds: int = 300
    max_retries: int = 3
    created_at: datetime
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }

class ProgressUpdateMessage(BaseModel):
    """进度更新消息模型"""
    task_id: str
    progress: int
    current_page: int
    total_pages: int
    message: str
    timestamp: datetime
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }
