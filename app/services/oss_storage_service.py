"""
OSS存储服务
实现与FileStorageService相同的接口，支持文件上传到OSS并返回URL
"""

import os
import shutil
import zipfile
import tempfile
from pathlib import Path
from typing import Optional, Dict, Any
from fastapi import UploadFile

from app.utils.oss_client import OSSClient, OSSClientError, create_oss_client
from app.config import Settings
from app.services.temp_path_service import get_temp_path_service
from app.core.logger import logger


class OSSStorageService:
    """OSS文件存储服务"""
    
    def __init__(self, endpoint: str, access_key_id: str, access_key_secret: str,
                 bucket_name: str, bid: str = "default", max_file_size: int = 100*1024*1024):
        """
        初始化OSS存储服务

        Args:
            endpoint: OSS服务端点
            access_key_id: 访问密钥ID
            access_key_secret: 访问密钥Secret
            bucket_name: 存储桶名称
            bid: 业务目录标识
            max_file_size: 最大文件大小限制
        """
        self.max_file_size = max_file_size

        # 使用统一临时路径服务
        self.temp_service = get_temp_path_service()
        
        # 创建OSS客户端
        try:
            self.oss_client = create_oss_client(
                endpoint=endpoint,
                access_key_id=access_key_id,
                access_key_secret=access_key_secret,
                bucket_name=bucket_name,
                bid=bid
            )
            
            # 测试连接
            if not self.oss_client.test_connection():
                raise OSSClientError("OSS connection test failed")
                
            logger.info(f"OSS存储服务初始化完成")
            logger.debug(f"OSS存储详情 - 存储桶: {bucket_name}, 业务目录: {bid}, 端点: {endpoint}")
            
        except Exception as e:
            logger.error(f"OSS存储服务初始化失败: {e}")
            raise
    
    def validate_file(self, file: UploadFile) -> tuple[bool, str]:
        """
        验证上传文件
        
        Args:
            file: 上传的文件对象
            
        Returns:
            tuple[bool, str]: (是否有效, 错误信息)
        """
        if not file.filename:
            return False, "文件名不能为空"
        
        # 检查文件大小
        if hasattr(file, 'size') and file.size is not None:
            if file.size == 0:
                return False, "文件不能为空"
            if file.size > self.max_file_size:
                return False, f"文件大小超过限制 ({self.max_file_size} bytes)"
        
        # 检查文件扩展名
        allowed_extensions = {'.pdf', '.docx', '.doc', '.txt', '.md', '.ofd'}
        file_ext = Path(file.filename).suffix.lower()
        if file_ext not in allowed_extensions:
            return False, f"不支持的文件类型: {file_ext}"
        
        return True, ""
    
    async def save_temp_file(self, file: UploadFile, task_id: str) -> str:
        """
        保存上传的文件到临时目录

        Args:
            file: 上传的文件对象
            task_id: 任务ID

        Returns:
            str: 临时文件路径
        """
        try:
            # 验证文件
            is_valid, message = self.validate_file(file)
            if not is_valid:
                raise ValueError(message)

            # 使用统一临时路径服务创建上传目录
            temp_dir = self.temp_service.get_upload_path(task_id)
            
            # 使用task_id + 扩展名作为内部文件名
            file_ext = Path(file.filename).suffix if file.filename else '.tmp'
            internal_filename = f"{task_id}{file_ext}"
            temp_file_path = temp_dir / internal_filename
            
            # 异步写入文件
            content = await file.read()
            with open(temp_file_path, 'wb') as f:
                f.write(content)
            
            # 记录文件信息
            file_size = len(content)
            logger.info(f"临时文件保存成功: {temp_file_path}, 大小: {file_size} bytes")
            
            return str(temp_file_path)
            
        except Exception as e:
            logger.error(f"保存临时文件失败: {task_id}, 错误: {e}")
            raise
    
    def save_result_zip(self, task_id: str, result_dir: Path, filename: str) -> str:
        """
        将处理结果文件直接上传到OSS（不打包ZIP）

        Args:
            task_id: 任务ID
            result_dir: 结果目录路径
            filename: 原始文件名

        Returns:
            str: OSS存储路径（bucket/bid/task_id/格式）
        """
        try:
            uploaded_files = []

            # 遍历结果目录中的所有文件
            for file_path in result_dir.rglob('*'):
                if file_path.is_file():
                    # 计算相对路径作为OSS中的文件名
                    relative_path = file_path.relative_to(result_dir)
                    oss_filename = str(relative_path).replace('\\', '/')  # 确保使用正斜杠

                    # 生成OSS对象键
                    object_key = self.oss_client.generate_object_key(task_id, oss_filename)

                    # 上传文件到OSS
                    oss_url = self.oss_client.upload_file(str(file_path), object_key)
                    uploaded_files.append({
                        'local_path': str(file_path),
                        'oss_key': object_key,
                        'oss_url': oss_url
                    })

                    logger.debug(f"文件上传成功: {file_path} -> {object_key}")

            if not uploaded_files:
                raise ValueError(f"结果目录为空或没有找到文件: {result_dir}")

            # 返回OSS存储路径（格式：bucket/bid/task_id/）
            oss_base_path = f"{self.oss_client.bucket_name}/{self.oss_client.bid}/{task_id}/"

            logger.info(f"结果文件上传成功: {task_id}, 共上传 {len(uploaded_files)} 个文件到 {oss_base_path}")
            return oss_base_path

        except Exception as e:
            logger.error(f"保存结果文件失败: {task_id}, 错误: {e}")
            raise
    
    def get_result_file_info(self, oss_path: str) -> Optional[Dict[str, Any]]:
        """
        获取结果文件信息

        Args:
            oss_path: OSS存储路径（格式：bucket/bid/task_id/）

        Returns:
            Dict[str, Any]: 文件信息
        """
        try:
            # OSS路径格式: bucket/bid/task_id/
            if not oss_path.endswith('/'):
                oss_path += '/'

            # 解析路径获取bucket、bid、task_id
            path_parts = oss_path.strip('/').split('/')
            if len(path_parts) < 3:
                return {'exists': False, 'path': oss_path, 'error': 'Invalid OSS path format'}

            bucket_name, bid, task_id = path_parts[0], path_parts[1], path_parts[2]

            # 检查路径是否匹配当前配置
            if bucket_name != self.oss_client.bucket_name or bid != self.oss_client.bid:
                return {'exists': False, 'path': oss_path, 'error': 'OSS path does not match current configuration'}

            # 列出该任务目录下的所有文件
            prefix = f"{bid}/{task_id}/"
            try:
                # 使用OSS客户端列出对象
                objects = []
                for obj in self.oss_client.bucket.list_objects(prefix=prefix, max_keys=100).object_list:
                    objects.append({
                        'key': obj.key,
                        'size': obj.size,
                        'last_modified': obj.last_modified
                    })

                if objects:
                    total_size = sum(obj['size'] for obj in objects)
                    return {
                        'exists': True,
                        'path': oss_path,
                        'file_count': len(objects),
                        'total_size': total_size,
                        'files': objects
                    }
                else:
                    return {'exists': False, 'path': oss_path, 'error': 'No files found in OSS path'}

            except Exception as list_error:
                logger.error(f"列出OSS对象失败: {prefix}, 错误: {list_error}")
                return {'exists': False, 'path': oss_path, 'error': f'Failed to list objects: {list_error}'}

        except Exception as e:
            logger.error(f"获取OSS路径信息失败: {oss_path}, 错误: {e}")
            return {'exists': False, 'path': oss_path, 'error': str(e)}
    
    def cleanup_temp_files(self, task_id: str) -> bool:
        """
        清理任务相关的临时文件和OSS文件

        Args:
            task_id: 任务ID

        Returns:
            bool: 清理是否成功
        """
        try:
            # 使用统一临时路径服务清理
            success = self.temp_service.cleanup_task_files(task_id)

            # 清理OSS中的任务文件（可选，根据需要启用）
            # self._cleanup_oss_task_files(task_id)

            if success:
                logger.info(f"临时文件清理完成: {task_id}")
            else:
                logger.warning(f"临时文件清理部分失败: {task_id}")
            return success

        except Exception as e:
            logger.error(f"清理临时文件失败: {task_id}, 错误: {e}")
            return False

    def _cleanup_oss_task_files(self, task_id: str) -> bool:
        """
        清理OSS中的任务文件（私有方法）

        Args:
            task_id: 任务ID

        Returns:
            bool: 清理是否成功
        """
        try:
            prefix = f"{self.oss_client.bid}/{task_id}/"

            # 列出所有相关文件
            objects_to_delete = []
            for obj in self.oss_client.bucket.list_objects(prefix=prefix).object_list:
                objects_to_delete.append(obj.key)

            # 批量删除文件
            if objects_to_delete:
                delete_result = self.oss_client.bucket.batch_delete_objects(objects_to_delete)
                logger.info(f"OSS任务文件清理完成: {task_id}, 删除 {len(objects_to_delete)} 个文件")

            return True

        except Exception as e:
            logger.error(f"清理OSS任务文件失败: {task_id}, 错误: {e}")
            return False
    
    def cleanup_expired_results(self, days: int = 7) -> int:
        """
        清理过期的结果文件
        
        注意：OSS存储的文件清理需要通过OSS生命周期规则配置，
        这里只是提供接口兼容性，实际清理由OSS服务端处理
        
        Args:
            days: 过期天数
            
        Returns:
            int: 清理的文件数量（OSS模式下返回0）
        """
        logger.info(f"OSS存储模式下，文件清理由OSS生命周期规则处理，过期时间: {days}天")
        return 0
    
    def get_storage_stats(self) -> dict:
        """
        获取存储统计信息
        
        Returns:
            dict: 存储统计信息
        """
        return {
            'storage_type': 'oss',
            'bucket_name': self.oss_client.bucket_name,
            'bid': self.oss_client.bid,
            'endpoint': self.oss_client.endpoint,
            'note': 'OSS存储统计信息需要通过OSS控制台查看'
        }
