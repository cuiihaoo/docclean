"""
异步API端点
"""

import uuid
import urllib.parse
from typing import Optional
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import APIRouter, UploadFile, File, Form, HTTPException, Depends
from fastapi.responses import FileResponse

from app.schemas.task import TaskSubmitRequest, TaskStatusResponse
from app.schemas.unified_response import UnifiedResponse
from app.constants import TASK_STATUS, STATUS_NAMES, ERROR_CODES
from app.services.task_manager import TaskManager
from app.services.file_storage_service import get_file_storage_service
from app.services.redis_service import get_redis_service
from app.producers.task_producer import get_task_producer
from app.services.oss_storage_service import OSSStorageService
from app.config import settings

from app.core.logger import logger

# 创建路由器
router = APIRouter(prefix="/v1/async", tags=["异步文件处理"])

# 依赖注入
def get_task_manager():
    """获取任务管理器"""
    return TaskManager()

@router.post("/submit", summary="提交文件处理任务")
async def submit_task(
    file: UploadFile = File(..., description="要处理的文件"),
    work_mode: str = Form(default="rule", description="工作模式: rule/ocr/auto"),
    enable_cleaning: bool = Form(default=False, description="是否启用清洗模式"),
    enable_image_caption: bool = Form(default=False, description="是否启用图片描述功能（OSS预签名URL + VLM描述）"),
    timeout_seconds: int = Form(default=900, description="任务超时时间(秒)，默认15分钟"),
    max_retries: int = Form(default=3, description="最大重试次数"),
    task_manager: TaskManager = Depends(get_task_manager)
):
    """
    提交文件处理任务
    
    返回格式:
    ```json
    {
        "success": true,
        "data": {
            "task_id": "uuid-string"
        }
    }
    ```
    """
    try:
        # 验证请求参数
        if work_mode not in ['rule', 'ocr', 'auto']:
            raise HTTPException(status_code=400, detail=ERROR_CODES['INVALID_WORK_MODE'])
        
        # 移除超时限制，允许用户自由设置
            
        # 计算相关超时值用于日志
        from app.config import Settings
        timeouts = Settings.calculate_timeouts(timeout_seconds)
        logger.info(f"任务超时配置: {timeouts}")
        
        if max_retries < 0 or max_retries > 10:
            raise HTTPException(status_code=400, detail="max_retries must be between 0 and 10")
        
        # 获取文件存储服务
        file_service = get_file_storage_service()
        
        # 验证文件
        is_valid, message = file_service.validate_file(file)
        if not is_valid:
            raise HTTPException(status_code=400, detail=message)
        
        # 生成任务ID
        task_id = str(uuid.uuid4())

        # 处理文件名：URL解码，解决根本问题
        if file.filename:
            file.filename = urllib.parse.unquote(file.filename)

        # 保存上传文件到临时目录
        temp_file_path = await file_service.save_temp_file(file, task_id)
        
        # 创建任务记录
        task = task_manager.create_task(
            task_id=task_id,
            filename=file.filename,
            work_mode=work_mode,
            enable_cleaning=enable_cleaning,
            enable_image_caption=enable_image_caption,
            timeout_seconds=timeout_seconds,
            max_retries=max_retries
        )
        
        if not task:
            raise HTTPException(status_code=500, detail=ERROR_CODES['SYSTEM_ERROR'])
        
        # 发送任务到消息队列
        try:
            producer = get_task_producer()
            task_data = {
                'task_id': task_id,
                'filename': file.filename,
                'file_content_path': temp_file_path,
                'work_mode': work_mode,
                'enable_cleaning': enable_cleaning,
                'enable_image_caption': enable_image_caption,
                'timeout_seconds': timeout_seconds,
                'max_retries': max_retries,
                'created_at': datetime.utcnow()
            }
            
            success = producer.send_file_processing_task(task_data)
            if not success:
                logger.warning(f"发送任务到消息队列失败，任务将保持pending状态: {task_id}")
        except Exception as e:
            logger.error(f"发送任务到消息队列异常: {task_id}, 错误: {e}")
            # 不抛出异常，任务仍然创建成功，可以手动处理
        
        logger.info(f"任务提交成功: {task_id}, 文件: {file.filename}")

        return UnifiedResponse.success({
            "task_id": task_id
        })
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"提交任务失败: {e}")
        raise HTTPException(status_code=500, detail=ERROR_CODES['SYSTEM_ERROR'])

@router.get("/status/{task_id}", summary="查询任务状态")
async def get_task_status(
    task_id: str,
    task_manager: TaskManager = Depends(get_task_manager)
):
    """
    查询任务状态
    
    返回格式:
    ```json
    {
        "success": true,
        "data": {
            "task_id": "uuid-string",
            "status": 2,
            "status_name": "completed",
            "progress": 100,
            "filename": "document.pdf",
            "work_mode": "rule",
            "enable_cleaning": false,
            "enable_image_caption": false,
            "created_at": "2023-01-01T00:00:00",
            "completed_at": "2023-01-01T00:05:00",
            "message": "处理完成"
        }
    }
    ```
    """
    try:
        # 先尝试从Redis缓存获取
        redis_service = get_redis_service()
        cached_task = redis_service.get_completed_task(task_id)
        
        if cached_task:
            logger.debug(f"从缓存获取任务状态: {task_id}")
            return UnifiedResponse.task_status(cached_task)

        # 从数据库获取
        task = task_manager.get_task(task_id)
        if not task:
            raise HTTPException(status_code=404, detail=ERROR_CODES['TASK_NOT_FOUND'])

        # 如果任务已完成，缓存结果
        if task['status'] in [TASK_STATUS['COMPLETED'], TASK_STATUS['FAILED'], TASK_STATUS['TIMEOUT']]:
            redis_service.cache_completed_task(task_id, task)

        logger.debug(f"查询任务状态: {task_id}, 状态: {task['status_name']}")

        return UnifiedResponse.task_status(task)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"查询任务状态失败: {task_id}, 错误: {e}")
        raise HTTPException(status_code=500, detail=ERROR_CODES['SYSTEM_ERROR'])

@router.get("/download/{task_id}", summary="下载处理结果")
async def download_result(
    task_id: str,
    task_manager: TaskManager = Depends(get_task_manager)
):
    """
    下载处理结果文件

    根据存储类型返回不同响应：
    - NAS存储：返回ZIP文件流
    - OSS存储：返回包含下载URL的JSON响应
    """
    try:
        # 获取任务信息
        task = task_manager.get_task(task_id)
        if not task:
            raise HTTPException(status_code=404, detail=ERROR_CODES['TASK_NOT_FOUND'])

        # 检查任务是否完成
        if task['status'] != TASK_STATUS['COMPLETED']:
            raise HTTPException(status_code=400, detail=ERROR_CODES['TASK_NOT_COMPLETED'])

        # 检查结果文件是否存在
        if not task['result_file_path']:
            raise HTTPException(status_code=404, detail=ERROR_CODES['RESULT_NOT_FOUND'])

        # 获取文件存储服务
        file_service = get_file_storage_service()
        file_info = file_service.get_result_file_info(task['result_file_path'])

        if not file_info or not file_info['exists']:
            raise HTTPException(status_code=404, detail=ERROR_CODES['RESULT_EXPIRED'])

        # 构建用户友好的下载文件名
        original_filename = Path(task['filename']).stem
        # 如果原文件名太长，截断处理
        if len(original_filename) > 100:
            original_filename = original_filename[:100]
        download_filename = f"{original_filename}_result.zip"

        logger.info(f"下载结果文件: {task_id}, 文件: {download_filename}")

        # 根据存储类型返回不同响应
        if settings.storage_type.lower() == "oss":
            # OSS存储：返回OSS存储路径
            oss_path = task['result_file_path']

            return UnifiedResponse.success({
                "oss_path": oss_path
            })
        else:
            # NAS存储：返回文件流
            return FileResponse(
                path=file_info['path'],
                filename=download_filename,
                media_type='application/zip'
            )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"下载结果文件失败: {task_id}, 错误: {e}")
        raise HTTPException(status_code=500, detail=ERROR_CODES['SYSTEM_ERROR'])



@router.get("/list", summary="列出任务")
async def list_tasks(
    status: Optional[int] = None,
    limit: int = 20,
    offset: int = 0,
    task_manager: TaskManager = Depends(get_task_manager)
):
    """
    列出任务（支持状态过滤和分页）
    
    参数:
    - status: 任务状态过滤 (0:pending, 1:processing, 2:completed, 3:failed, 4:timeout)
    - limit: 每页数量 (1-100)
    - offset: 偏移量
    
    返回格式:
    ```json
    {
        "success": true,
        "data": [
            {
                "task_id": "uuid-string",
                "filename": "document.pdf",
                "status": 2,
                "status_name": "completed",
                "created_at": "2023-01-01T00:00:00"
            }
        ]
    }
    ```
    """
    try:
        # 验证参数
        if limit < 1 or limit > 100:
            raise HTTPException(status_code=400, detail="limit must be between 1 and 100")
        
        if offset < 0:
            raise HTTPException(status_code=400, detail="offset must be >= 0")
        
        if status is not None and status not in TASK_STATUS.values():
            raise HTTPException(status_code=400, detail="invalid status value")
        
        # 获取任务列表
        tasks = task_manager.list_tasks(status=status, limit=limit, offset=offset)

        logger.debug(f"列出任务: 状态={status}, 数量={len(tasks)}")

        return UnifiedResponse.success(tasks)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"列出任务失败: 错误: {e}")
        raise HTTPException(status_code=500, detail=ERROR_CODES['SYSTEM_ERROR'])
