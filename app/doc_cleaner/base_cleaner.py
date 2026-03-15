from abc import ABC, abstractmethod
from pathlib import Path
from typing import Union, Optional
import json

from app.core.logger import logger


class BaseCleaner(ABC):
    """
    文档清理器基类，定义所有清理器的通用接口
    """

    def __init__(self, filepath: Union[str, Path]):
        """
        初始化基类

        Args:
            filepath: 文件路径，支持字符串或Path对象
        """
        # 统一转换为Path对象进行内部处理
        self.filepath = Path(filepath)
        if not self.filepath.exists():
            raise FileNotFoundError(f'文件不存在: {self.filepath}')
    
    @abstractmethod
    def clean(self) -> bool:
        """
        执行文档清理的主要逻辑
        
        Returns:
            bool: 清理是否成功
        """
        pass
    
    @abstractmethod
    def export_to_json(self, output_dir: str, task_id: str = None, **kwargs) -> str:
        """
        导出为JSON格式

        Args:
            output_dir: 输出目录
            task_id: 任务ID，用于图片处理
            **kwargs: 其他可选参数（如enable_image_caption等）

        Returns:
            str: JSON文件路径
        """
        pass
    
    @abstractmethod
    def export_to_md(self, output_dir: str) -> str:
        """
        导出为Markdown格式
        
        Args:
            output_dir: 输出目录
            
        Returns:
            str: Markdown文件路径
        """
        pass
    
    @abstractmethod
    def save_image(self, output_dir: str) -> None:
        """
        保存图片文件
        
        Args:
            output_dir: 输出目录
        """
        pass
    
    def get_file_stem(self) -> str:
        """
        获取文件名（不含扩展名）

        Returns:
            str: 文件名
        """
        return self.filepath.stem

    def get_file_suffix(self) -> str:
        """
        获取文件扩展名

        Returns:
            str: 文件扩展名
        """
        return self.filepath.suffix.lower()

    def ensure_output_dir(self, output_dir: Union[str, Path]) -> None:
        """
        确保输出目录存在

        Args:
            output_dir: 输出目录路径
        """
        Path(output_dir).mkdir(exist_ok=True, parents=True)

    def get_filepath_str(self) -> str:
        """
        获取文件路径的字符串表示

        Returns:
            str: 文件路径字符串
        """
        return str(self.filepath)

    def close_document(self) -> None:
        """
        关闭文档资源的默认实现

        子类如果需要特殊的资源清理逻辑，可以重写此方法
        """
        pass

    def process_images_in_json(self, json_file_path: str, task_id: str, enable_image_caption: bool = False, output_dir: str = None) -> str:
        """
        处理JSON文件中的图片：生成预签名URL并获取VLM描述

        Args:
            json_file_path: JSON文件路径
            task_id: 任务ID
            enable_image_caption: 是否启用图片描述功能
            output_dir: 输出目录（包含image子目录）

        Returns:
            str: 处理后的JSON文件路径
        """
        try:
            # 检查是否启用图片描述功能
            if not enable_image_caption:
                logger.info("图片描述功能未启用，跳过图片处理")
                return json_file_path

            # 导入图片处理服务
            from app.services.image_processing_service import create_image_processing_service

            # 创建图片处理服务
            logger.info(f"[SERVICE] 正在创建图片处理服务...")
            image_service = create_image_processing_service()
            if not image_service:
                logger.warning(f"[SERVICE] 图片处理服务创建失败，跳过图片处理")
                return json_file_path
            logger.info(f"[SERVICE] 图片处理服务创建成功")

            # 读取JSON文件
            with open(json_file_path, 'r', encoding='utf-8') as f:
                json_data = json.load(f)

            # 处理图片（传递输出目录以便上传图片到OSS）
            processed_data = image_service.process_document_images(json_data, task_id, output_dir)

            # 写回JSON文件
            with open(json_file_path, 'w', encoding='utf-8') as f:
                json.dump(processed_data, f, indent=4, ensure_ascii=False)

            logger.info(f"图片处理完成，JSON文件已更新: {json_file_path}")
            return json_file_path

        except Exception as e:
            logger.error(f"处理JSON文件中的图片失败: {e}")
            # 即使图片处理失败，也返回原始文件路径，不影响主流程
            return json_file_path
