"""
NAS文件存储服务
"""

import os
import shutil
import zipfile
import aiofiles
from pathlib import Path
from typing import Optional, List
from fastapi import UploadFile
import time
from datetime import datetime

from app.constants import SUPPORTED_FILE_EXTENSIONS, MAX_FILE_SIZE
from app.services.temp_path_service import get_temp_path_service
from app.core.logger import logger

class FileStorageService:
    """NAS文件存储服务"""

    def __init__(self):
        """初始化文件存储服务"""
        # 使用统一临时路径服务
        self.temp_service = get_temp_path_service()

        # 结果存储路径也使用统一路径下的results子目录
        self.nas_base_path = self.temp_service.base_path / "results"
        self.nas_base_path.mkdir(parents=True, exist_ok=True)

        logger.info(f"文件存储服务初始化完成")
        logger.info(f"结果存储路径: {self.nas_base_path}")
        logger.info(f"统一文件路径服务: {self.temp_service.base_path}")

    def validate_file(self, file: UploadFile) -> tuple[bool, str]:
        """验证上传文件"""
        # 检查文件名
        if not file.filename:
            return False, "文件名不能为空"
            
        # 检查文件扩展名
        file_ext = Path(file.filename).suffix.lower().lstrip('.')
        if file_ext not in SUPPORTED_FILE_EXTENSIONS:
            return False, f"不支持的文件格式: {file_ext}"
            
        # 检查文件大小
        if hasattr(file, 'size') and file.size is not None:
            if file.size == 0:
                return False, "文件不能为空"
            if file.size > MAX_FILE_SIZE:
                return False, f"文件过大，最大支持 {MAX_FILE_SIZE // (1024*1024)}MB"
            
        return True, "文件验证通过"

    async def save_temp_file(self, file: UploadFile, task_id: str) -> str:
        """保存上传的文件到临时目录"""
        try:
            # 验证文件
            is_valid, message = self.validate_file(file)
            if not is_valid:
                raise ValueError(message)
                
            # 使用统一临时路径服务创建上传目录
            task_temp_dir = self.temp_service.get_upload_path(task_id)

            # 使用task_id + 扩展名作为内部文件名，解决文件名长度和特殊字符问题
            file_ext = Path(file.filename).suffix if file.filename else '.tmp'
            internal_filename = f"{task_id}{file_ext}"
            temp_file_path = task_temp_dir / internal_filename
            
            # 异步写入文件
            async with aiofiles.open(temp_file_path, 'wb') as f:
                content = await file.read()
                await f.write(content)
                
            # 记录文件信息
            file_size = len(content)
            logger.info(f"临时文件保存成功: {temp_file_path}, 大小: {file_size} bytes")
            
            return str(temp_file_path)
            
        except Exception as e:
            logger.error(f"保存临时文件失败: {task_id}, 错误: {e}")
            raise e

    def save_result_zip(self, task_id: str, result_dir: Path, filename: str) -> str:
        """将处理结果打包为ZIP并保存到NAS"""
        try:
            # 创建结果存储目录
            result_storage_dir = self.nas_base_path / task_id
            result_storage_dir.mkdir(parents=True, exist_ok=True)

            # 使用task_id作为ZIP文件名，解决文件名长度问题
            zip_filename = f"{task_id}_result.zip"
            zip_file_path = result_storage_dir / zip_filename

            # 创建ZIP文件
            with zipfile.ZipFile(zip_file_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                if result_dir.is_file():
                    # 如果是单个文件
                    zipf.write(result_dir, result_dir.name)
                else:
                    # 如果是目录，递归添加所有文件
                    for file_path in result_dir.rglob('*'):
                        if file_path.is_file():
                            # 保持相对路径结构
                            arcname = file_path.relative_to(result_dir)
                            zipf.write(file_path, arcname)

            # 获取ZIP文件大小
            zip_size = zip_file_path.stat().st_size
            logger.info(f"结果文件打包成功: {zip_file_path}, 大小: {zip_size} bytes")

            # 返回相对于NAS基础路径的相对路径
            return str(zip_file_path.relative_to(self.nas_base_path))
            
        except Exception as e:
            logger.error(f"打包结果文件失败: {task_id}, 错误: {e}")
            raise e

    def get_result_file_path(self, relative_path: str) -> str:
        """获取结果文件的完整路径"""
        return str(self.nas_base_path / relative_path)

    def get_result_file_info(self, relative_path: str) -> Optional[dict]:
        """获取结果文件信息"""
        try:
            full_path = Path(self.get_result_file_path(relative_path))
            if not full_path.exists():
                return None
                
            stat = full_path.stat()
            return {
                'path': str(full_path),
                'size': stat.st_size,
                'created_time': datetime.fromtimestamp(stat.st_ctime),
                'modified_time': datetime.fromtimestamp(stat.st_mtime),
                'exists': True
            }
        except Exception as e:
            logger.error(f"获取文件信息失败: {relative_path}, 错误: {e}")
            return None

    def cleanup_temp_files(self, task_id: str):
        """清理临时文件"""
        try:
            # 使用统一临时路径服务清理
            success = self.temp_service.cleanup_task_files(task_id)
            if success:
                logger.info(f"临时文件清理成功: {task_id}")
            else:
                logger.warning(f"临时文件清理部分失败: {task_id}")
        except Exception as e:
            logger.error(f"清理临时文件失败: {task_id}, 错误: {e}")

    def cleanup_expired_results(self, days: int = 7) -> int:
        """清理过期的结果文件"""
        try:
            current_time = time.time()
            cutoff_time = current_time - (days * 24 * 3600)
            deleted_count = 0

            for task_dir in self.nas_base_path.iterdir():
                if task_dir.is_dir():
                    # 检查目录修改时间
                    if task_dir.stat().st_mtime < cutoff_time:
                        shutil.rmtree(task_dir)
                        deleted_count += 1
                        logger.debug(f"删除过期结果目录: {task_dir}")

            logger.info(f"清理过期结果完成，删除 {deleted_count} 个目录")
            return deleted_count
            
        except Exception as e:
            logger.error(f"清理过期结果失败, 错误: {e}")
            return 0

    def get_storage_stats(self) -> dict:
        """获取存储统计信息"""
        try:
            def get_dir_size(path: Path) -> int:
                """计算目录大小"""
                total_size = 0
                if path.exists():
                    for file_path in path.rglob('*'):
                        if file_path.is_file():
                            total_size += file_path.stat().st_size
                return total_size

            # 计算结果存储大小
            results_size = get_dir_size(self.nas_base_path)
            results_task_count = len([d for d in self.nas_base_path.iterdir() if d.is_dir()]) if self.nas_base_path.exists() else 0

            # 计算统一临时路径总大小
            unified_temp_size = get_dir_size(self.temp_service.base_path)

            # 统计各子目录
            subdirs_stats = {}
            total_temp_dirs = 0
            for subdir in ['uploads', 'processing', 'images', 'conversions', 'system']:
                subdir_path = self.temp_service.base_path / subdir
                if subdir_path.exists():
                    subdir_size = get_dir_size(subdir_path)
                    dir_count = len([d for d in subdir_path.iterdir() if d.is_dir()])
                    total_temp_dirs += dir_count
                    subdirs_stats[subdir] = {
                        'size_bytes': subdir_size,
                        'size_mb': round(subdir_size / (1024 * 1024), 2),
                        'dir_count': dir_count
                    }
                else:
                    subdirs_stats[subdir] = {'size_bytes': 0, 'size_mb': 0, 'dir_count': 0}

            return {
                'storage_type': 'nas',
                'unified_temp_path': str(self.temp_service.base_path),
                'results_storage': {
                    'path': str(self.nas_base_path),
                    'size_bytes': results_size,
                    'size_mb': round(results_size / (1024 * 1024), 2),
                    'task_count': results_task_count
                },
                'temp_storage': {
                    'total_size_bytes': unified_temp_size,
                    'total_size_mb': round(unified_temp_size / (1024 * 1024), 2),
                    'total_dir_count': total_temp_dirs,
                    'subdirs': subdirs_stats
                },
                'total_size_mb': round((results_size + unified_temp_size) / (1024 * 1024), 2)
            }

        except Exception as e:
            logger.error(f"获取存储统计失败, 错误: {e}")
            return {'error': str(e)}

    def list_task_files(self, task_id: str) -> List[dict]:
        """列出任务相关的所有文件"""
        try:
            files = []
            
            # 检查结果文件
            result_dir = self.nas_base_path / task_id
            if result_dir.exists():
                for file_path in result_dir.rglob('*'):
                    if file_path.is_file():
                        stat = file_path.stat()
                        files.append({
                            'type': 'result',
                            'path': str(file_path),
                            'relative_path': str(file_path.relative_to(self.nas_base_path)),
                            'name': file_path.name,
                            'size': stat.st_size,
                            'created_time': datetime.fromtimestamp(stat.st_ctime),
                            'modified_time': datetime.fromtimestamp(stat.st_mtime)
                        })
            
            # 检查临时文件 - 使用统一临时路径服务
            temp_upload_dir = self.temp_service.get_upload_path(task_id)
            if temp_upload_dir.exists():
                for file_path in temp_upload_dir.rglob('*'):
                    if file_path.is_file():
                        stat = file_path.stat()
                        files.append({
                            'type': 'temp',
                            'path': str(file_path),
                            'relative_path': str(file_path.relative_to(self.temp_service.base_path)),
                            'name': file_path.name,
                            'size': stat.st_size,
                            'created_time': datetime.fromtimestamp(stat.st_ctime),
                            'modified_time': datetime.fromtimestamp(stat.st_mtime)
                        })
            
            return files
            
        except Exception as e:
            logger.error(f"列出任务文件失败: {task_id}, 错误: {e}")
            return []


# 存储服务工厂
from app.services.oss_storage_service import OSSStorageService
from app.config import Settings

# 全局文件存储服务实例
file_storage_service = None

def create_storage_service(config: Settings):
    """
    根据配置创建存储服务实例

    Args:
        config: 应用配置

    Returns:
        存储服务实例（FileStorageService 或 OSSStorageService）
    """
    if config.storage_type.lower() == "oss":
        # 创建OSS存储服务
        return OSSStorageService(
            endpoint=config.oss_endpoint,
            access_key_id=config.oss_access_key_id,
            access_key_secret=config.oss_access_key_secret,
            bucket_name=config.oss_bucket_name,
            bid=config.oss_bid,
            max_file_size=config.max_file_size
        )
    else:
        # 创建NAS存储服务（默认）
        return FileStorageService()

def init_file_storage_service(config: Settings = None):
    """
    初始化文件存储服务

    Args:
        config: 应用配置对象，如果提供则使用工厂模式创建
    """
    global file_storage_service

    if config:
        # 使用工厂模式创建存储服务
        file_storage_service = create_storage_service(config)
    else:
        # 向后兼容：直接创建NAS存储服务
        file_storage_service = FileStorageService()

    return file_storage_service

def get_file_storage_service():
    """获取文件存储服务实例"""
    if not file_storage_service:
        raise RuntimeError("文件存储服务未初始化，请先调用 init_file_storage_service()")
    return file_storage_service
