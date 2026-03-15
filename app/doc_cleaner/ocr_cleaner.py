import json
import os
import subprocess
import time
import hashlib
from pathlib import Path
from app.core.logger import logger
from .snowflake import IdWorker
from .utils import calculate_time
from .base_cleaner import BaseCleaner
from app.config import settings
import shutil
import requests

def compute_workgroup_hash(path: str) -> str:
        """
        Compute a deterministic hash for a group of paths.

        Args:
            work_paths: List of paths (local or S3)

        Returns:
            SHA1 hash of the sorted paths
        """
        sha1 = hashlib.sha1()
        sha1.update(path.encode("utf-8"))
        return sha1.hexdigest()

def process_and_stream_file(file_path):
    with open(file_path, "r", encoding="utf-8") as file:
        for line in file:
            # 对每一行进行 encode('utf-8').decode('unicode-escape') 操作
            processed_line = line.encode('utf-8').decode('unicode-escape')
            yield processed_line

def clean_file(filepath):
    filepath_obj = Path(filepath)
    if filepath_obj.exists():
        filepath_obj.unlink()


class OcrCleaner(BaseCleaner):
    def __init__(self, filepath) -> None:
        super().__init__(filepath)
        self.origin_data = None
        self.url = os.getenv("OCR_MODEL_URL", "")
        self.key = os.getenv("OCR_MODEL_KEY", "")

    
    def try_connect(self):
        """
        尝试连接OCR模型的/v1/models接口以验证服务可用性
        
        返回值:
            bool: 连接成功返回True
            
        异常:
            Exception: 连接失败时抛出包含详细信息的异常
        """
        # 检查模型URL是否配置
        if not self.url:
            error_msg = "OCR模型URL未配置"
            logger.error(error_msg)
            raise Exception(error_msg)
        
        try:
            # 准备请求头
            headers = {}
            if self.key:
                headers["Authorization"] = f"Bearer {self.key}"
            
            # 规范化URL路径
            endpoint = f"{self.url.rstrip('/')}/v1/models"
            
            # 发送GET请求
            response = requests.get(
                endpoint,
                headers=headers,
                timeout=10
            )
            
            # 处理响应
            if response.status_code == 200:
                logger.info("成功连接OCR模型服务")
                return True
            
            # 非200状态码处理
            error_msg = f"连接OCR模型失败。状态码: {response.status_code}, 响应内容: {response.text}"
            logger.error(error_msg)
            raise Exception(error_msg)
                
        except requests.exceptions.RequestException as e:
            # 处理请求异常
            error_msg = f"连接OCR模型时发生网络错误: {endpoint},e:{e}"
            logger.error(error_msg)
            raise Exception(error_msg)


    def ocr_clean(self):

        logger.info("开始ocr解析...")
        self.try_connect()
        try:
            if not self.filepath.exists():
                FileNotFoundError(f"文件错误: {self.filepath} 源文件不存在")

            # 使用统一临时路径服务创建OCR工作目录
            try:
                from app.services.temp_path_service import get_temp_path_service
                temp_service = get_temp_path_service()
                workspace_dir = str(temp_service.get_ocr_workspace_path())
            except Exception as e:
                # 统一临时路径服务未初始化，系统无法正常运行
                logger.error(f"统一临时路径服务未初始化，OCR处理无法创建工作目录: {e}")
                logger.error("请确保在应用启动时调用 init_temp_path_service() 初始化服务")
                logger.error("系统退出以避免在Docker容器内创建不可控的临时文件")
                import sys
                sys.exit(1)

            ## 执行命令行进行解析
            command = [
                "python", "-m", "app.olmocr.pipeline",
                workspace_dir,
                "--pdfs", str(self.filepath),
            ]
            logger.info(f"执行的cmd命令为{command}")
            # 执行命令
            process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,  # 行缓冲
            )
            while True:
                line = process.stdout.readline()
                if not line and process.poll() is not None:
                    break
                if line:
                    logger.info(f"cmd输出为:{line.strip()}")


            # 检查命令执行结果
            process.wait()

            logger.info(f"原文件路径为:{self.filepath}")
            hash = compute_workgroup_hash(str(self.filepath))
            logger.info(f"生成的hash为:{hash}")
            output_filename = f"output_{hash}.jsonl"
            logger.info(f"生成的文件名为：{output_filename}")
            output_path = Path(workspace_dir) / "results" / output_filename
            logger.info(f"生成的文件路径为：{output_path}")

            if not output_path.exists():
                raise Exception(f"未生成解析文件")

            with open(output_path, "r", encoding="utf-8") as f:
                self.origin_data = json.load(f)

            # 清理解析后文件
            clean_file(output_path)
            # 清理任务队列文件
            work_index_list_file = Path(workspace_dir) / "work_index_list.csv.zstd"
            clean_file(work_index_list_file)

        except Exception as e:
            raise Exception(f"ocr解析错误:{str(e)}")

    def export_to_json(self, output_dir, task_id: str = None, **kwargs):
        json_dict = {
                    "data_type": self.filepath.suffix.lstrip('.').lower(),
                    "id": IdWorker(1, 2, 0).get_id(),
                    "title": self.filepath.stem,
                    "content": [],
                }

        if not self.origin_data.get("text"):
            logger.warning("no data found")

        for pdf_page in self.origin_data.get("attributes", {}).get("pdf_page_numbers", []):
            left, right , page_num = pdf_page
            new_content = {
                "section_id": page_num,
                "section_title": "",
                "section_content": self.origin_data.get("text", "")[left:right],
                "title_level": -1,
                "page_num": [page_num - 1],
                "text_bbox": [],
                "related_images": []
            }
            json_dict["content"].append(new_content)

        json_data = json.dumps(json_dict, indent=4, ensure_ascii=False)
        self.ensure_output_dir(output_dir)
        json_filepath = Path(output_dir) / f"{self.filepath.stem}.json"

        with open(json_filepath, "w", encoding="utf-8") as json_file:
            json_file.write(json_data)

        # OCR模式直接处理图片内容，不需要额外的图片描述

        return str(json_filepath)
        

    def export_to_md(self, output_dir):
        self.ensure_output_dir(output_dir)
        md_filepath = Path(output_dir) / f"{self.filepath.stem}.md"

        with open(md_filepath, "w", encoding="utf-8") as md_file:
            md_file.write(self.origin_data.get("text", ""))

        return str(md_filepath)
 
    def save_image(self, output_dir):
        pass


    @calculate_time
    def clean(self) -> None:
        self.ocr_clean()
        return True
