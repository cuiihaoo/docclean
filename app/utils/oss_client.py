"""
OSS客户端工具类
提供OSS连接管理和基础操作封装
"""

import os
from typing import Optional, Dict, Any, List
from pathlib import Path

try:
    import oss2
    from oss2.exceptions import OssError, NoSuchBucket, NoSuchKey
except ImportError:
    oss2 = None
    OssError = Exception
    NoSuchBucket = Exception
    NoSuchKey = Exception

from app.core.logger import logger


class OSSClientError(Exception):
    """OSS客户端异常"""
    pass


class OSSClient:
    """OSS客户端封装类"""
    
    def __init__(self, endpoint: str, access_key_id: str, access_key_secret: str, 
                 bucket_name: str, bid: str = "default"):
        """
        初始化OSS客户端
        
        Args:
            endpoint: OSS服务端点
            access_key_id: 访问密钥ID
            access_key_secret: 访问密钥Secret
            bucket_name: 存储桶名称
            bid: 业务目录标识
        """
        if not oss2:
            raise OSSClientError("oss2 package is not installed. Please install it with: pip install oss2")
            
        if not all([endpoint, access_key_id, access_key_secret, bucket_name]):
            raise OSSClientError("OSS configuration is incomplete. Please check endpoint, access_key_id, access_key_secret, and bucket_name")
        
        self.endpoint = endpoint
        self.access_key_id = access_key_id
        self.access_key_secret = access_key_secret
        self.bucket_name = bucket_name
        self.bid = bid
        
        # 创建认证对象
        self.auth = oss2.Auth(access_key_id, access_key_secret)
        
        # 创建Bucket对象
        self.bucket = oss2.Bucket(self.auth, endpoint, bucket_name)
        
        logger.info(f"OSS客户端初始化完成: bucket={bucket_name}, bid={bid}")
    
    def test_connection(self) -> bool:
        """
        测试OSS连接
        
        Returns:
            bool: 连接是否成功
        """
        try:
            # 尝试获取bucket信息
            bucket_info = self.bucket.get_bucket_info()
            logger.info(f"OSS连接测试成功: {bucket_info.name}")
            return True
        except Exception as e:
            logger.error(f"OSS连接测试失败: {e}")
            return False
    
    def generate_object_key(self, task_id: str, filename: str) -> str:
        """
        生成OSS对象键
        
        Args:
            task_id: 任务ID
            filename: 文件名
            
        Returns:
            str: OSS对象键，格式为 {bid}/{task_id}/{filename}
        """
        return f"{self.bid}/{task_id}/{filename}"
    
    def upload_file(self, local_file_path: str, object_key: str) -> str:
        """
        上传文件到OSS
        
        Args:
            local_file_path: 本地文件路径
            object_key: OSS对象键
            
        Returns:
            str: OSS文件URL
            
        Raises:
            OSSClientError: 上传失败时抛出异常
        """
        try:
            if not os.path.exists(local_file_path):
                raise OSSClientError(f"Local file not found: {local_file_path}")
            
            # 上传文件
            result = self.bucket.put_object_from_file(object_key, local_file_path)
            
            if result.status == 200:
                # 生成文件URL
                file_url = f"https://{self.bucket_name}.{self.endpoint.replace('https://', '')}/{object_key}"
                logger.info(f"文件上传成功: {local_file_path} -> {file_url}")
                return file_url
            else:
                raise OSSClientError(f"Upload failed with status: {result.status}")
                
        except OssError as e:
            logger.error(f"OSS上传失败: {e}")
            raise OSSClientError(f"OSS upload failed: {e}")
        except Exception as e:
            logger.error(f"文件上传异常: {e}")
            raise OSSClientError(f"File upload error: {e}")
    
    def delete_object(self, object_key: str) -> bool:
        """
        删除OSS对象
        
        Args:
            object_key: OSS对象键
            
        Returns:
            bool: 删除是否成功
        """
        try:
            result = self.bucket.delete_object(object_key)
            if result.status == 204:
                logger.info(f"OSS对象删除成功: {object_key}")
                return True
            else:
                logger.warning(f"OSS对象删除失败: {object_key}, status: {result.status}")
                return False
        except NoSuchKey:
            logger.info(f"OSS对象不存在，视为删除成功: {object_key}")
            return True
        except Exception as e:
            logger.error(f"删除OSS对象异常: {object_key}, 错误: {e}")
            return False
    
    def object_exists(self, object_key: str) -> bool:
        """
        检查OSS对象是否存在
        
        Args:
            object_key: OSS对象键
            
        Returns:
            bool: 对象是否存在
        """
        try:
            self.bucket.head_object(object_key)
            return True
        except NoSuchKey:
            return False
        except Exception as e:
            logger.error(f"检查OSS对象存在性异常: {object_key}, 错误: {e}")
            return False
    
    def get_object_info(self, object_key: str) -> Optional[Dict[str, Any]]:
        """
        获取OSS对象信息
        
        Args:
            object_key: OSS对象键
            
        Returns:
            Dict[str, Any]: 对象信息，包含size、last_modified等
        """
        try:
            result = self.bucket.head_object(object_key)
            return {
                'size': result.content_length,
                'last_modified': result.last_modified,
                'etag': result.etag,
                'content_type': result.content_type
            }
        except NoSuchKey:
            return None
        except Exception as e:
            logger.error(f"获取OSS对象信息异常: {object_key}, 错误: {e}")
            return None
    
    def generate_presigned_url(self, object_key: str, expires: int = 3600) -> str:
        """
        生成预签名URL

        Args:
            object_key: OSS对象键
            expires: 过期时间（秒），默认1小时

        Returns:
            str: 预签名URL
        """
        try:
            from datetime import datetime, timedelta
            url = self.bucket.sign_url('GET', object_key, expires)
            expire_time = datetime.now() + timedelta(seconds=expires)
            logger.debug(f"生成预签名URL: {object_key} | 过期时间: {expires}s ({expire_time.strftime('%Y-%m-%d %H:%M:%S')}) | URL: {url}")
            return url
        except Exception as e:
            logger.error(f"生成预签名URL异常: {object_key}, 错误: {e}")
            # 如果生成预签名URL失败，返回直接URL
            return f"https://{self.bucket_name}.{self.endpoint.replace('https://', '')}/{object_key}"

    def generate_presigned_urls_batch(self, object_keys: List[str], expires: int = 3600) -> Dict[str, str]:
        """
        批量生成预签名URL

        Args:
            object_keys: OSS对象键列表
            expires: 过期时间（秒），默认1小时

        Returns:
            Dict[str, str]: 对象键到预签名URL的映射
        """
        result = {}
        for object_key in object_keys:
            try:
                from datetime import datetime, timedelta
                url = self.bucket.sign_url('GET', object_key, expires)
                result[object_key] = url
                expire_time = datetime.now() + timedelta(seconds=expires)
                logger.debug(f"批量生成预签名URL: {object_key} | 过期时间: {expires}s ({expire_time.strftime('%Y-%m-%d %H:%M:%S')}) | URL: {url}")
            except Exception as e:
                logger.error(f"批量生成预签名URL异常: {object_key}, 错误: {e}")
                # 如果生成预签名URL失败，返回直接URL
                result[object_key] = f"https://{self.bucket_name}.{self.endpoint.replace('https://', '')}/{object_key}"

        logger.info(f"批量生成预签名URL完成，共处理 {len(object_keys)} 个对象")
        return result


def create_oss_client(endpoint: str, access_key_id: str, access_key_secret: str,
                     bucket_name: str, bid: str = "default") -> OSSClient:
    """
    创建OSS客户端实例
    
    Args:
        endpoint: OSS服务端点
        access_key_id: 访问密钥ID
        access_key_secret: 访问密钥Secret
        bucket_name: 存储桶名称
        bid: 业务目录标识
        
    Returns:
        OSSClient: OSS客户端实例
    """
    return OSSClient(endpoint, access_key_id, access_key_secret, bucket_name, bid)
