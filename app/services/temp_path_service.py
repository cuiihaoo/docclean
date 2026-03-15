"""
统一临时路径管理服务

提供统一的临时文件路径管理，支持不同类型的临时文件存储需求：
- uploads: 文件上传临时存储
- processing: 文件处理中间结果
- images: PDF图片提取临时存储
- conversions: 文件格式转换临时存储
- results: 处理结果存储（原async-results）
- system: 系统级临时文件
"""

import tempfile
import time
import shutil
from pathlib import Path
from typing import Optional
from app.core.logger import logger


class TempPathService:
    """统一临时路径管理服务"""
    
    def __init__(self, base_path: str = "/mnt/unified-temp"):
        """
        初始化临时路径服务
        
        Args:
            base_path: 统一临时路径基础目录
        """
        self.base_path = Path(base_path)
        self._ensure_directories()
        logger.info(f"统一临时路径服务初始化完成: {self.base_path}")
    
    def _ensure_directories(self):
        """确保所有子目录存在"""
        subdirs = ['uploads', 'processing', 'images', 'conversions', 'results', 'system']
        for subdir in subdirs:
            dir_path = self.base_path / subdir
            dir_path.mkdir(parents=True, exist_ok=True)
            logger.debug(f"确保目录存在: {dir_path}")
    
    def get_upload_path(self, task_id: str) -> Path:
        """
        获取上传文件路径 (保持task_id命名)
        
        Args:
            task_id: 任务ID
            
        Returns:
            Path: 上传文件目录路径
        """
        upload_dir = self.base_path / "uploads" / task_id
        upload_dir.mkdir(parents=True, exist_ok=True)
        return upload_dir
    
    def get_processing_path(self, task_id: str, prefix: str = "") -> Path:
        """
        获取处理路径 (保持现有前缀+task_id命名)
        
        Args:
            task_id: 任务ID
            prefix: 路径前缀 (如 sync_result, async_result)
            
        Returns:
            Path: 处理目录路径
        """
        if prefix:
            dir_name = f"{prefix}_{task_id}"
        else:
            dir_name = task_id
        
        processing_dir = self.base_path / "processing" / dir_name
        processing_dir.mkdir(parents=True, exist_ok=True)
        return processing_dir
    
    def get_images_path(self) -> Path:
        """
        获取图片提取路径 (随机生成，保持现状)
        
        Returns:
            Path: 图片目录路径
        """
        images_base = self.base_path / "images"
        images_base.mkdir(parents=True, exist_ok=True)
        temp_dir = tempfile.mkdtemp(dir=str(images_base))
        return Path(temp_dir)
    
    def get_conversion_path(self) -> Path:
        """
        获取格式转换路径 (随机生成，保持现状)
        
        Returns:
            Path: 转换目录路径
        """
        conversions_base = self.base_path / "conversions"
        conversions_base.mkdir(parents=True, exist_ok=True)
        temp_dir = tempfile.mkdtemp(dir=str(conversions_base))
        return Path(temp_dir)
    
    def get_system_path(self, prefix: str) -> Path:
        """
        获取系统临时路径 (如LibreOffice)

        Args:
            prefix: 系统服务前缀 (如 soffice)

        Returns:
            Path: 系统临时目录路径
        """
        dir_name = f"{prefix}_{time.time()}"
        system_dir = self.base_path / "system" / dir_name
        system_dir.mkdir(parents=True, exist_ok=True)
        return system_dir

    def get_ocr_workspace_path(self) -> Path:
        """
        获取OCR工作目录路径 (固定路径，供olmocr模块使用)

        Returns:
            Path: OCR工作目录路径
        """
        ocr_dir = self.base_path / "processing" / "ocr_workspace"
        ocr_dir.mkdir(parents=True, exist_ok=True)
        return ocr_dir
    

    
    def cleanup_task_files(self, task_id: str) -> bool:
        """
        清理指定任务的所有临时文件
        
        Args:
            task_id: 任务ID
            
        Returns:
            bool: 清理是否成功
        """
        try:
            cleaned_count = 0
            
            # 清理uploads目录下的task_id目录
            upload_dir = self.base_path / "uploads" / task_id
            if upload_dir.exists():
                shutil.rmtree(upload_dir)
                cleaned_count += 1
                logger.debug(f"清理上传目录: {upload_dir}")
            
            # 清理processing目录下包含task_id的目录
            processing_base = self.base_path / "processing"
            if processing_base.exists():
                for dir_path in processing_base.glob(f"*{task_id}*"):
                    if dir_path.is_dir():
                        shutil.rmtree(dir_path)
                        cleaned_count += 1
                        logger.debug(f"清理处理目录: {dir_path}")

                # 清理OCR工作目录中的临时文件（但保留目录结构）
                ocr_workspace = processing_base / "ocr_workspace"
                if ocr_workspace.exists():
                    # 清理OCR结果文件（基于文件名包含task_id或hash）
                    results_dir = ocr_workspace / "results"
                    if results_dir.exists():
                        for file_path in results_dir.glob("*"):
                            if file_path.is_file():
                                # 清理所有结果文件，因为OCR是即用即清理的
                                file_path.unlink()
                                logger.debug(f"清理OCR结果文件: {file_path}")

                    # 清理工作队列文件
                    work_index_file = ocr_workspace / "work_index_list.csv.zstd"
                    if work_index_file.exists():
                        work_index_file.unlink()
                        logger.debug(f"清理OCR队列文件: {work_index_file}")
            
            # 注意：results目录存储的是永久结果文件，不应该在任务完成后立即清理
            # 结果文件的清理应该通过 cleanup_expired_results() 方法按时间策略清理
            
            logger.info(f"任务临时文件清理完成: {task_id}, 清理 {cleaned_count} 个目录")
            return True

        except Exception as e:
            logger.error(f"清理任务临时文件失败: {task_id}, 错误: {e}")
            return False

    def cleanup_expired_temp_dirs(self, hours: int = 24) -> int:
        """
        清理过期的随机临时目录

        Args:
            hours: 过期时间（小时），超过此时间的目录将被清理

        Returns:
            int: 清理的目录数量
        """
        try:
            import time
            current_time = time.time()
            cutoff_time = current_time - (hours * 3600)  # 转换为秒
            cleaned_count = 0

            # 清理 images/ 下的随机目录
            images_base = self.base_path / "images"
            if images_base.exists():
                for dir_path in images_base.iterdir():
                    if dir_path.is_dir():
                        # 检查目录修改时间
                        if dir_path.stat().st_mtime < cutoff_time:
                            shutil.rmtree(dir_path)
                            cleaned_count += 1
                            logger.debug(f"清理过期图片目录: {dir_path}")

            # 清理 conversions/ 下的随机目录
            conversions_base = self.base_path / "conversions"
            if conversions_base.exists():
                for dir_path in conversions_base.iterdir():
                    if dir_path.is_dir():
                        # 检查目录修改时间
                        if dir_path.stat().st_mtime < cutoff_time:
                            shutil.rmtree(dir_path)
                            cleaned_count += 1
                            logger.debug(f"清理过期转换目录: {dir_path}")

            # 清理 system/ 下的时间戳目录
            system_base = self.base_path / "system"
            if system_base.exists():
                for dir_path in system_base.iterdir():
                    if dir_path.is_dir():
                        # 检查目录修改时间
                        if dir_path.stat().st_mtime < cutoff_time:
                            shutil.rmtree(dir_path)
                            cleaned_count += 1
                            logger.debug(f"清理过期系统目录: {dir_path}")

            # 清理 OCR 工作目录中的过期文件
            ocr_workspace = self.base_path / "processing" / "ocr_workspace"
            if ocr_workspace.exists():
                # 清理过期的结果文件
                results_dir = ocr_workspace / "results"
                if results_dir.exists():
                    for file_path in results_dir.iterdir():
                        if file_path.is_file() and file_path.stat().st_mtime < cutoff_time:
                            file_path.unlink()
                            cleaned_count += 1
                            logger.debug(f"清理过期OCR结果文件: {file_path}")

                # 清理过期的队列文件
                for file_path in ocr_workspace.glob("work_index_list.*"):
                    if file_path.is_file() and file_path.stat().st_mtime < cutoff_time:
                        file_path.unlink()
                        cleaned_count += 1
                        logger.debug(f"清理过期OCR队列文件: {file_path}")

            logger.info(f"随机临时目录清理完成: 清理 {cleaned_count} 个过期目录/文件 (超过 {hours} 小时)")
            return cleaned_count

        except Exception as e:
            logger.error(f"清理随机临时目录失败, 错误: {e}")
            return 0
    

    



# 全局服务实例
_temp_path_service: Optional[TempPathService] = None


def init_temp_path_service(base_path: str = "/mnt/unified-temp") -> TempPathService:
    """
    初始化统一临时路径服务
    
    Args:
        base_path: 统一临时路径基础目录
        
    Returns:
        TempPathService: 服务实例
    """
    global _temp_path_service
    _temp_path_service = TempPathService(base_path)
    return _temp_path_service


def get_temp_path_service() -> TempPathService:
    """
    获取统一临时路径服务实例
    
    Returns:
        TempPathService: 服务实例
        
    Raises:
        RuntimeError: 如果服务未初始化
    """
    if not _temp_path_service:
        raise RuntimeError("统一临时路径服务未初始化，请先调用 init_temp_path_service()")
    return _temp_path_service
