"""
图片处理服务
基于imageCaption.py实现OSS预签名URL生成和VLM图片描述功能
"""

import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import requests

from app.config import settings
from app.core.logger import logger
from app.utils.oss_client import OSSClient


@dataclass
class VLMConfig:
    """VLM模型配置"""
    url: str
    api_key: str
    model_code: str
    prompt_text: str
    max_workers: int
    request_timeout: int


class VLMClient:
    """VLM模型客户端"""
    
    def __init__(self, config: VLMConfig):
        self.config = config
    
    def describe_image(self, image_url: str) -> str:
        """
        调用VLM模型描述图片内容
        
        Args:
            image_url: 图片URL
            
        Returns:
            str: 图片描述文本
        """
        messages = [self._create_message(self.config.prompt_text, image_url)]
        payload = {
            "model": self.config.model_code,
            "messages": messages,
            "stream": False
        }
        
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json; charset=UTF-8"
        }

        logger.debug(f"VLM请求开始 - Model: {self.config.model_code} | Timeout: {self.config.request_timeout}s | URL: {self.config.url} | Headers: {headers} | Payload: {payload}")
        
        try:
            response = requests.post(
                self.config.url, 
                headers=headers, 
                json=payload, 
                timeout=self.config.request_timeout
            )
            if response.status_code == 200:
                content = response.content.decode('utf-8')
                resp_data = json.loads(content)
                try:
                    content_value = resp_data["choices"][0]["message"]["content"]
                    return content_value
                except Exception as e:
                    logger.error(f"VLM响应解析错误: {str(e)} | 原始响应: {content}")
                    return ""
            else:
                error_content = response.content.decode('utf-8') if response.content else "无响应内容"
                logger.error(f"VLM请求失败 | 状态码: {response.status_code} | 完整响应: {error_content}")
                return ""
        except Exception as e:
            logger.error(f"VLM请求异常: {str(e)} | URL: {self.config.url}")
            return ""

    def _create_message(self, text: str, image_url: str) -> Dict:
        """创建VLM请求消息"""
        return {
            "role": "user",
            "content": [
                {
                    "type": "text",
                    "text": text,
                },
                {
                    "type": "image_url",
                    "image_url": {
                        "url": image_url
                    }
                }
            ]
        }


class ImageProcessingService:
    """图片处理服务"""
    
    def __init__(self, oss_client: OSSClient, vlm_client: VLMClient):
        self.oss_client = oss_client
        self.vlm_client = vlm_client
        # 存储图片分辨率信息，用于VLM过滤
        self.image_resolutions: Dict[str, tuple] = {}
    
    def process_document_images(self, json_data: Dict[str, Any], task_id: str, output_dir: str = None) -> Dict[str, Any]:
        """
        处理文档中的图片：上传到OSS、生成预签名URL并获取VLM描述

        Args:
            json_data: 文档JSON数据
            task_id: 任务ID
            output_dir: 输出目录（包含image子目录）

        Returns:
            Dict[str, Any]: 处理后的JSON数据
        """

        logger.info(f"开始处理文档图片，任务ID: {task_id}")

        # 收集所有需要处理的图片
        logger.info("开始收集文档中的图片...")
        image_map = self._collect_images(json_data)
        logger.info(f"图片收集完成，找到 {len(image_map)} 个章节包含图片")

        if not image_map:
            logger.info("未找到需要处理的图片，跳过图片处理")
            return json_data

        # 如果提供了输出目录，先上传图片到OSS
        if output_dir:
            logger.info(f"开始上传图片到OSS，输出目录: {output_dir}")
            self._upload_images_to_oss(image_map, task_id, output_dir)
            logger.info("图片上传到OSS完成")

        # 生成预签名URL
        logger.info("开始生成预签名URL...")
        presigned_urls = self._generate_presigned_urls(image_map, task_id)
        logger.info(f"生成预签名URL完成，共 {len(presigned_urls)} 个URL")

        # 获取VLM图片描述
        logger.info("开始获取VLM图片描述...")
        image_descriptions = self._get_image_descriptions(presigned_urls)
        logger.info(f"获取VLM描述完成，共 {len(image_descriptions)} 个描述")

        # 更新JSON数据
        logger.info(f"开始更新JSON数据，描述数量: {len(image_descriptions)}")
        logger.info(f"描述内容预览: {list(image_descriptions.keys())[:5]}")
        updated_data = self._update_json_data(json_data, presigned_urls, image_descriptions)

        # 清理本地图片文件，避免重复上传
        if output_dir:
            self._cleanup_local_images(output_dir)

        # 计算实际处理的图片总数
        total_images = sum(len(images) for images in image_map.values())
        logger.info(f"图片处理完成，共处理 {total_images} 张图片")
        return updated_data
    
    def _collect_images(self, json_data: Dict[str, Any]) -> Dict[int, List[str]]:
        """收集文档中的所有图片"""
        image_map = {}
        content_list = json_data.get("content", [])

        logger.info(f"开始收集图片，共 {len(content_list)} 个内容项")

        for i, item in enumerate(content_list):
            section_id = item.get("section_id")
            related_images = item.get("related_images", [])

            logger.info(f"内容项 {i+1}: section_id={section_id}, related_images={related_images}")

            if related_images and section_id:
                image_map[section_id] = related_images
                logger.info(f"收集到章节 {section_id} 的 {len(related_images)} 张图片")

        logger.info(f"图片收集结果: {dict(image_map)}")
        return image_map

    def _upload_images_to_oss(self, image_map: Dict[int, List[str]], task_id: str, output_dir: str) -> None:
        """上传图片到OSS"""
        from pathlib import Path
        from PIL import Image

        # 收集所有图片文件名
        all_images = []
        for images in image_map.values():
            all_images.extend(images)

        if not all_images:
            return

        # 图片本地目录
        image_dir = Path(output_dir) / "image"
        if not image_dir.exists():
            logger.warning(f"图片目录不存在: {image_dir}")
            return

        # 清空之前的分辨率信息
        self.image_resolutions.clear()
        
        uploaded_count = 0
        resolution_read_count = 0
        for image_name in all_images:
            local_image_path = image_dir / image_name

            if not local_image_path.exists():
                logger.warning(f"图片文件不存在: {local_image_path}")
                continue

            try:
                # 读取图片分辨率信息（在上传前进行，确保文件稳定）
                try:
                    with Image.open(local_image_path) as img:
                        width, height = img.size
                        self.image_resolutions[image_name] = (width, height)
                        resolution_read_count += 1
                        logger.debug(f"图片分辨率读取成功: {image_name} ({width}x{height})")
                except Exception as e:
                    logger.warning(f"读取图片分辨率失败: {image_name}, 错误: {e}")
                    # 分辨率读取失败时设置默认值，不影响上传
                    self.image_resolutions[image_name] = (0, 0)

                # 生成OSS对象键
                object_key = self.oss_client.generate_object_key(task_id, f"image/{image_name}")

                # 上传图片到OSS
                oss_url = self.oss_client.upload_file(str(local_image_path), object_key)
                uploaded_count += 1

                logger.info(f"图片上传成功: {image_name} -> {object_key}")

            except Exception as e:
                logger.error(f"图片上传失败: {image_name}, 错误: {e}")

        logger.info(f"图片上传完成，成功上传 {uploaded_count}/{len(all_images)} 张图片，分辨率读取 {resolution_read_count}/{len(all_images)} 张图片")

    def _generate_presigned_urls(self, image_map: Dict[int, List[str]], task_id: str) -> Dict[str, str]:
        """生成预签名URL"""
        # 收集所有图片文件名
        all_images = []
        for images in image_map.values():
            all_images.extend(images)
        
        # 生成OSS对象键
        object_keys = []
        for image_name in all_images:
            object_key = self.oss_client.generate_object_key(task_id, f"image/{image_name}")
            object_keys.append(object_key)
        
        # 批量生成预签名URL
        presigned_urls = self.oss_client.generate_presigned_urls_batch(
            object_keys, 
            settings.oss_presigned_url_expires
        )
        
        # 转换为图片名到URL的映射
        image_url_map = {}
        for i, image_name in enumerate(all_images):
            object_key = object_keys[i]
            image_url_map[image_name] = presigned_urls[object_key]
        
        return image_url_map
    
    def _get_image_descriptions(self, image_url_map: Dict[str, str]) -> Dict[str, str]:
        """并发获取图片描述"""
        from app.config import settings
        
        descriptions = {}

        if not image_url_map:
            logger.info("没有图片需要处理VLM描述")
            return descriptions

        # 根据分辨率过滤图片
        filtered_url_map = {}
        skipped_count = 0
        
        if settings.vlm_resolution_filter_enabled:
            logger.info(f"VLM分辨率过滤已启用，最小尺寸: {settings.vlm_min_image_width}x{settings.vlm_min_image_height}")
            
            for image_name, url in image_url_map.items():
                # 获取图片分辨率信息
                resolution = self.image_resolutions.get(image_name, (0, 0))
                width, height = resolution
                
                # 检查是否符合最小分辨率要求
                if width >= settings.vlm_min_image_width and height >= settings.vlm_min_image_height:
                    filtered_url_map[image_name] = url
                    logger.debug(f"图片通过分辨率过滤: {image_name} ({width}x{height})")
                else:
                    skipped_count += 1
                    # 为跳过的图片设置空描述
                    descriptions[image_name] = ""
                    logger.info(f"图片因分辨率过小被跳过VLM处理: {image_name} ({width}x{height})")
        else:
            logger.info("VLM分辨率过滤已禁用，所有图片将进行VLM处理")
            filtered_url_map = image_url_map

        logger.info(f"分辨率过滤结果: 总图片 {len(image_url_map)} 张，通过过滤 {len(filtered_url_map)} 张，跳过 {skipped_count} 张")

        if not filtered_url_map:
            logger.info("所有图片都被分辨率过滤跳过，无需VLM处理")
            return descriptions

        logger.info(f"开始获取 {len(filtered_url_map)} 张图片的VLM描述")

        with ThreadPoolExecutor(max_workers=self.vlm_client.config.max_workers) as executor:
            # 提交所有任务（仅处理通过过滤的图片）
            future_to_image = {
                executor.submit(self.vlm_client.describe_image, url): image_name
                for image_name, url in filtered_url_map.items()
            }

            logger.info(f"已提交 {len(future_to_image)} 个VLM任务到线程池")

            # 收集结果
            success_count = 0
            for future in as_completed(future_to_image):
                image_name = future_to_image[future]
                try:
                    logger.info(f"正在处理图片: {image_name}")
                    description = future.result()
                    descriptions[image_name] = description
                    if description:
                        success_count += 1
                        logger.info(f"图片描述成功: {image_name}, 描述长度: {len(description)}")
                    else:
                        logger.warning(f"图片描述为空: {image_name}")
                except Exception as e:
                    logger.error(f"获取图片描述失败: {image_name}, 错误: {e}")
                    descriptions[image_name] = ""

        # 统计有效描述数量和过滤统计
        valid_descriptions = {k: v for k, v in descriptions.items() if v.strip()}
        vlm_processed_count = len(filtered_url_map)
        total_images = len(image_url_map)
        logger.info(f"VLM描述完成，总图片: {total_images}，VLM处理: {vlm_processed_count}，分辨率过滤: {skipped_count}，成功描述: {success_count}，有效描述: {len(valid_descriptions)}个")
        return descriptions
    
    def _update_json_data(self, json_data: Dict[str, Any],
                         presigned_urls: Dict[str, str],
                         descriptions: Dict[str, str]) -> Dict[str, Any]:
        """更新JSON数据"""
        content_list = json_data.get("content", [])

        # 统计有效描述数量
        valid_descriptions = {k: v for k, v in descriptions.items() if v.strip()}
        logger.info(f"开始更新JSON数据，共 {len(content_list)} 个内容项")
        logger.info(f"总描述: {len(descriptions)} 个，有效描述: {len(valid_descriptions)} 个，预签名URL: {len(presigned_urls)} 个")

        updated_sections = 0
        for i, item in enumerate(content_list):
            # 更新related_images为预签名URL
            related_images = item.get("related_images", [])
            if related_images:
                item["related_images"] = [
                    presigned_urls.get(img, img) for img in related_images
                ]
                logger.info(f"章节 {i+1} 更新了 {len(related_images)} 个related_images")

            # 更新section_content中的图片描述
            section_content = item.get("section_content", "")
            if section_content and related_images:
                # 检查是否有有效的图片描述
                has_valid_descriptions = any(
                    descriptions.get(img, "").strip() for img in related_images
                )

                if has_valid_descriptions:
                    logger.info(f"章节 {i+1} 开始替换图片标签, 相关图片: {related_images}")
                    updated_content = self._replace_image_tags(
                        section_content, related_images, valid_descriptions
                    )
                    if updated_content != section_content:
                        item["section_content"] = updated_content
                        updated_sections += 1
                        logger.info(f"章节 {i+1} 的图片描述已更新")
                    else:
                        logger.info(f"章节 {i+1} 的图片描述未发生变化")
                else:
                    logger.info(f"章节 {i+1} 跳过图片标签替换，因为没有有效的图片描述")

        logger.info(f"JSON数据更新完成，共更新了 {updated_sections} 个章节的图片描述")
        return json_data
    
    def _replace_image_tags(self, content: str, image_names: List[str],
                           descriptions: Dict[str, str]) -> str:
        """替换内容中的图片标签"""
        # 过滤出有效描述（非空且非纯空白）
        valid_descriptions = {k: v for k, v in descriptions.items() if v.strip()}

        if not valid_descriptions:
            logger.info("没有有效的图片描述，跳过标签替换")
            return content

        # 支持两种格式：<img src="..."> 和 <img src="...">...</img>
        pattern1 = r"<img\s+([^>]+)>"  # 自闭合标签
        pattern2 = r"<img\s+([^>]+)>(.*?)</img>"  # 带结束标签

        logger.info(f"开始替换图片标签, 有效描述: {list(valid_descriptions.keys())}")

        replacement_count = 0

        def replace_func_with_closing(match):
            nonlocal replacement_count
            tag_attrs = match.group(1)
            current_content = match.group(2)

            # 尝试从属性中提取图片名
            src_match = re.search(r'src="([^"]+)"', tag_attrs)
            if src_match:
                img_src = src_match.group(1)
                img_name = img_src.split('/')[-1]

                logger.info(f"找到图片标签(带结束): {img_name}")

                # 如果有有效描述，则替换内容
                if img_name in valid_descriptions:
                    replacement_count += 1
                    new_content = f"<img {tag_attrs}>{valid_descriptions[img_name]}</img>"
                    description_preview = valid_descriptions[img_name][:20] + "..." if len(valid_descriptions[img_name]) > 20 else valid_descriptions[img_name]
                    logger.info(f"替换图片 {img_name} 成功，描述长度: {len(valid_descriptions[img_name])}, 内容: {description_preview}")
                    return new_content
                else:
                    logger.info(f"图片 {img_name} 没有有效描述，跳过替换")

            return match.group(0)  # 保持原样

        def replace_func_self_closing(match):
            nonlocal replacement_count
            tag_attrs = match.group(1)

            # 尝试从属性中提取图片名
            src_match = re.search(r'src="([^"]+)"', tag_attrs)
            if src_match:
                img_src = src_match.group(1)
                img_name = img_src.split('/')[-1]

                logger.info(f"找到图片标签(自闭合): {img_name}")

                # 如果有有效描述，则替换为带结束标签的格式
                if img_name in valid_descriptions:
                    replacement_count += 1
                    new_content = f"<img {tag_attrs}>{valid_descriptions[img_name]}</img>"
                    description_preview = valid_descriptions[img_name][:20] + "..." if len(valid_descriptions[img_name]) > 20 else valid_descriptions[img_name]
                    logger.info(f"替换图片 {img_name} 成功，描述长度: {len(valid_descriptions[img_name])}, 内容: {description_preview}")
                    return new_content
                else:
                    logger.info(f"图片 {img_name} 没有有效描述，跳过替换")

            return match.group(0)  # 保持原样

        # 先处理带结束标签的格式
        result = re.sub(pattern2, replace_func_with_closing, content)
        # 再处理自闭合标签的格式
        result = re.sub(pattern1, replace_func_self_closing, result)

        logger.info(f"图片标签替换完成，共替换 {replacement_count} 个标签")

        return result

    def _cleanup_local_images(self, output_dir: str) -> None:
        """
        清理本地图片文件，避免重复上传

        Args:
            output_dir: 输出目录
        """
        try:
            import shutil
            from pathlib import Path

            image_dir = Path(output_dir) / "image"
            if image_dir.exists():
                logger.info(f"开始清理本地图片文件: {image_dir}")
                shutil.rmtree(image_dir)
                logger.info("本地图片文件清理完成，避免重复上传")
            else:
                logger.info(f"本地图片目录不存在，无需清理: {image_dir}")

        except Exception as e:
            logger.warning(f"清理本地图片文件时出现警告: {e}")
            # 清理失败不影响主流程，只是会导致重复上传


def create_image_processing_service() -> Optional[ImageProcessingService]:
    """创建图片处理服务实例"""
    
    # 检查必要的配置
    if not all([
        settings.vlm_api_url,
        settings.vlm_api_key,
        settings.vlm_model_code,
        settings.oss_endpoint,
        settings.oss_access_key_id,
        settings.oss_access_key_secret,
        settings.oss_bucket_name
    ]):
        logger.warning("图片处理配置不完整，跳过创建服务")
        return None
    
    try:
        # 创建OSS客户端
        from app.utils.oss_client import create_oss_client
        oss_client = create_oss_client(
            endpoint=settings.oss_endpoint,
            access_key_id=settings.oss_access_key_id,
            access_key_secret=settings.oss_access_key_secret,
            bucket_name=settings.oss_bucket_name,
            bid=settings.oss_bid
        )
        
        # 创建VLM客户端
        vlm_config = VLMConfig(
            url=settings.vlm_api_url,
            api_key=settings.vlm_api_key,
            model_code=settings.vlm_model_code,
            prompt_text=settings.vlm_prompt_text,
            max_workers=settings.vlm_max_workers,
            request_timeout=settings.vlm_request_timeout
        )
        vlm_client = VLMClient(vlm_config)
        
        # 创建图片处理服务
        service = ImageProcessingService(oss_client, vlm_client)
        logger.info("图片处理服务创建成功")
        return service
        
    except Exception as e:
        logger.error(f"创建图片处理服务失败: {e}")
        return None
