"""
同步API端点
"""

import uuid
import urllib.parse
import tempfile
import time
from pathlib import Path

from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from fastapi.responses import FileResponse

from app.schemas.unified_response import UnifiedResponse
from app.constants import ERROR_CODES
from app.services.file_storage_service import get_file_storage_service
from app.services.temp_path_service import get_temp_path_service
from app.workers.pdf_worker import PDFProcessorPool
from app.config import settings

from app.core.logger import logger

# 创建路由器
router = APIRouter(prefix="/v1/sync", tags=["同步文件处理"])

# PDF处理器池（全局单例）
pdf_processor_pool = None

def get_pdf_processor():
    """获取PDF处理器池"""
    global pdf_processor_pool
    if pdf_processor_pool is None:
        pdf_processor_pool = PDFProcessorPool(
            max_workers=settings.pdf_pool_max_workers,
            maxtasksperchild=settings.pdf_pool_maxtasksperchild
        )
    return pdf_processor_pool

@router.post("/process", summary="同步文件处理")
async def sync_process_file(
    file: UploadFile = File(..., description="要处理的文件"),
    work_mode: str = Form(default="rule", description="工作模式: rule/ocr/auto"),
    enable_cleaning: bool = Form(default=False, description="是否启用清洗模式"),
    enable_image_caption: bool = Form(default=False, description="是否启用图片描述功能（OSS预签名URL + VLM描述）"),
    timeout_seconds: int = Form(default=600, description="处理超时时间(秒)，默认10分钟")
):
    """
    同步处理文件并根据存储类型返回结果

    NAS存储模式返回ZIP文件流
    OSS存储模式返回JSON格式:
    ```json
    {
        "success": true,
        "data": {
            "oss_path": "bucket/bid/task_id/",
            "task_id": "uuid-string",
            "processing_time": 45.2,
            "file_count": 3
        }
    }
    ```
    """
    start_time = time.time()
    task_id = str(uuid.uuid4())
    temp_file_path = None
    temp_output_dir = None

    try:
        # 验证请求参数
        if work_mode not in ['rule', 'ocr', 'auto']:
            raise HTTPException(status_code=400, detail=ERROR_CODES['INVALID_WORK_MODE'])

        # 移除超时限制，允许用户自由设置

        # 获取文件存储服务
        file_service = get_file_storage_service()

        # 验证文件
        is_valid, message = file_service.validate_file(file)
        if not is_valid:
            raise HTTPException(status_code=400, detail=message)

        # 处理文件名：URL解码
        if file.filename:
            file.filename = urllib.parse.unquote(file.filename)

        logger.info(f"开始同步处理文件: {file.filename}, 任务ID: {task_id}, 模式: {work_mode}")

        # 保存上传文件到临时目录
        temp_file_path = await file_service.save_temp_file(file, task_id)

        # 使用统一临时路径服务创建处理目录
        temp_service = get_temp_path_service()
        temp_output_dir = temp_service.get_processing_path(task_id, "sync_result")

        # 获取PDF处理器并处理文件
        pdf_processor = get_pdf_processor()

        logger.info(f"提交文件到处理器: {temp_file_path}")
        result = pdf_processor.submit_task(
            file_path=temp_file_path,
            work_mode=work_mode,
            enable_cleaning=enable_cleaning,
            output_dir=str(temp_output_dir),
            timeout=timeout_seconds,
            task_id=task_id,
            enable_image_caption=enable_image_caption
        )

        if result['status'] != 'success':
            raise Exception(f"文件处理失败: {result.get('error', 'Unknown error')}")

        processing_time = time.time() - start_time
        logger.info(f"文件处理完成: {task_id}, 耗时: {processing_time:.2f}s")

        # 保存结果文件
        result_path = file_service.save_result_zip(
            task_id=task_id,
            result_dir=temp_output_dir,
            filename=file.filename
        )

        # 清理临时文件
        file_service.cleanup_temp_files(task_id)

        # 根据存储类型返回不同格式的响应
        if settings.storage_type.lower() == "oss":
            # OSS存储：返回JSON格式的OSS路径
            file_info = file_service.get_result_file_info(result_path)
            file_count = file_info.get('file_count', 0) if file_info and file_info.get('exists') else 0

            return UnifiedResponse.success({
                "oss_path": result_path,
                "task_id": task_id,
                "processing_time": round(processing_time, 2),
                "file_count": file_count
            })
        else:
            # NAS存储：返回ZIP文件流
            file_info = file_service.get_result_file_info(result_path)
            if not file_info or not file_info['exists']:
                raise HTTPException(status_code=404, detail=ERROR_CODES['RESULT_NOT_FOUND'])

            # 构建用户友好的下载文件名
            original_filename = Path(file.filename).stem if file.filename else "result"
            if len(original_filename) > 100:
                original_filename = original_filename[:100]
            download_filename = f"{original_filename}_result.zip"

            logger.info(f"返回文件流: {task_id}, 文件: {download_filename}")

            return FileResponse(
                path=file_info['path'],
                filename=download_filename,
                media_type='application/zip'
            )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"同步处理文件失败: {task_id}, 错误: {e}")

        # 清理临时文件
        try:
            if temp_file_path:
                file_service = get_file_storage_service()
                file_service.cleanup_temp_files(task_id)
        except Exception as cleanup_error:
            logger.warning(f"清理临时文件失败: {cleanup_error}")

        # 清理临时输出目录
        try:
            if temp_output_dir and temp_output_dir.exists():
                import shutil
                shutil.rmtree(temp_output_dir)
        except Exception as cleanup_error:
            logger.warning(f"清理临时输出目录失败: {cleanup_error}")

        raise HTTPException(status_code=500, detail=ERROR_CODES['SYSTEM_ERROR'])

@router.get("/health", summary="同步服务健康检查")
async def sync_health_check():
    """检查同步服务的健康状态"""
    try:
        # 检查PDF处理器状态
        pdf_processor = get_pdf_processor()
        processor_status = "healthy" if pdf_processor.pool else "unhealthy"
        
        # 检查存储服务状态
        file_service = get_file_storage_service()
        storage_stats = file_service.get_storage_stats()
        
        return UnifiedResponse.success({
            "processor_status": processor_status,
            "storage_type": settings.storage_type,
            "storage_stats": storage_stats,
            "max_timeout": 1800,
            "supported_modes": ["rule", "ocr", "auto"]
        })
        
    except Exception as e:
        logger.error(f"同步服务健康检查失败: {e}")
        raise HTTPException(status_code=500, detail=f"健康检查失败: {str(e)}")
