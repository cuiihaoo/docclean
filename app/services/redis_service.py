"""
Redis缓存服务
"""

import json
import redis
from typing import Optional, Dict, Any
from contextlib import contextmanager
import uuid
import time

from app.constants import TASK_STATUS, REDIS_KEYS
from app.core.logger import logger

class RedisService:
    """Redis缓存服务"""
    
    def __init__(self, host: str = 'localhost', port: int = 6379, db: int = 0, 
                 password: Optional[str] = None, socket_timeout: int = 5):
        """初始化Redis服务"""
        self.redis_client = redis.Redis(
            host=host,
            port=port,
            db=db,
            password=password,
            socket_timeout=socket_timeout,
            decode_responses=True
        )
        
        # 测试连接
        try:
            self.redis_client.ping()
            logger.info(f"Redis连接成功: {host}:{port}")
        except Exception as e:
            logger.error(f"Redis连接失败: {e}")
            raise e

    def cache_completed_task(self, task_id: str, task_data: Dict[str, Any]):
        """缓存已完成状态的任务（不会再变化）"""
        if task_data.get('status') in [TASK_STATUS['COMPLETED'], TASK_STATUS['FAILED'], TASK_STATUS['TIMEOUT']]:
            # 使用基于任务超时的动态计算TTL
            from app.config import settings
            # 尝试从任务数据中获取原始任务超时，如果没有则使用默认值
            task_timeout = task_data.get('timeout_seconds', settings.default_task_timeout)
            timeouts = settings.calculate_timeouts(task_timeout)
            ttl = timeouts['task_cache_ttl']
            
            key = f"{REDIS_KEYS['COMPLETED_TASK']}{task_id}"
            try:
                self.redis_client.setex(key, ttl, json.dumps(task_data, ensure_ascii=False))
                logger.debug(f"任务缓存成功: {task_id}, TTL: {ttl}秒")
            except Exception as e:
                logger.error(f"任务缓存失败: {task_id}, 错误: {e}")

    def get_completed_task(self, task_id: str) -> Optional[Dict[str, Any]]:
        """获取已完成任务的缓存"""
        key = f"{REDIS_KEYS['COMPLETED_TASK']}{task_id}"
        try:
            cached_data = self.redis_client.get(key)
            if cached_data:
                return json.loads(cached_data)
        except Exception as e:
            logger.error(f"获取任务缓存失败: {task_id}, 错误: {e}")
        return None

    def set_task_progress(self, task_id: str, progress_data: Dict[str, Any], ttl: int = 3600):
        """设置任务进度缓存"""
        key = f"{REDIS_KEYS['TASK_PROGRESS']}{task_id}"
        try:
            self.redis_client.setex(key, ttl, json.dumps(progress_data, ensure_ascii=False))
        except Exception as e:
            logger.error(f"设置任务进度缓存失败: {task_id}, 错误: {e}")

    def get_task_progress(self, task_id: str) -> Optional[Dict[str, Any]]:
        """获取任务进度缓存"""
        key = f"{REDIS_KEYS['TASK_PROGRESS']}{task_id}"
        try:
            cached_data = self.redis_client.get(key)
            if cached_data:
                return json.loads(cached_data)
        except Exception as e:
            logger.error(f"获取任务进度缓存失败: {task_id}, 错误: {e}")
        return None

    def mark_message_processed(self, task_id: str, msg_id: str, ttl: int = 3600):
        """标记消息已处理（幂等性检查）"""
        key = f"{REDIS_KEYS['PROCESSED_MSG']}{task_id}:{msg_id}"
        try:
            return self.redis_client.setnx(key, "1") and self.redis_client.expire(key, ttl)
        except Exception as e:
            logger.error(f"标记消息处理失败: {task_id}:{msg_id}, 错误: {e}")
            return False

    def is_message_processed(self, task_id: str, msg_id: str) -> bool:
        """检查消息是否已处理"""
        key = f"{REDIS_KEYS['PROCESSED_MSG']}{task_id}:{msg_id}"
        try:
            return self.redis_client.exists(key) > 0
        except Exception as e:
            logger.error(f"检查消息处理状态失败: {task_id}:{msg_id}, 错误: {e}")
            return False

    def delete_cache(self, pattern: str):
        """删除匹配模式的缓存"""
        try:
            keys = self.redis_client.keys(pattern)
            if keys:
                self.redis_client.delete(*keys)
                logger.info(f"删除缓存成功: {len(keys)} 个键")
        except Exception as e:
            logger.error(f"删除缓存失败: {pattern}, 错误: {e}")

    def cleanup_expired_cache(self):
        """清理过期缓存（Redis会自动处理TTL，这里主要用于手动清理）"""
        try:
            # 清理已处理消息缓存（保留1小时）
            processed_keys = self.redis_client.keys(f"{REDIS_KEYS['PROCESSED_MSG']}*")
            current_time = time.time()
            
            for key in processed_keys:
                ttl = self.redis_client.ttl(key)
                if ttl == -1:  # 没有设置TTL的键
                    self.redis_client.expire(key, 3600)  # 设置1小时TTL
                    
            logger.info("缓存清理完成")
        except Exception as e:
            logger.error(f"缓存清理失败: {e}")


class RedisLock:
    """Redis分布式锁（兼容Redis 4.0）"""
    
    def __init__(self, redis_client: redis.Redis, key: str, timeout: int = 10):
        self.redis_client = redis_client
        self.key = f"{REDIS_KEYS['TASK_LOCK']}{key}"
        self.timeout = timeout
        self.identifier = str(uuid.uuid4())
        self.acquired = False
    
    def __enter__(self):
        # Redis 4.0 使用SET NX EX实现分布式锁
        try:
            if self.redis_client.set(self.key, self.identifier, nx=True, ex=self.timeout):
                self.acquired = True
                logger.debug(f"获取锁成功: {self.key}")
                return self
            else:
                raise Exception(f"无法获取锁: {self.key}")
        except Exception as e:
            logger.error(f"获取锁失败: {self.key}, 错误: {e}")
            raise e
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.acquired:
            try:
                # Lua脚本确保只删除自己的锁
                lua_script = """
                if redis.call("get", KEYS[1]) == ARGV[1] then
                    return redis.call("del", KEYS[1])
                else
                    return 0
                end
                """
                result = self.redis_client.eval(lua_script, 1, self.key, self.identifier)
                if result:
                    logger.debug(f"释放锁成功: {self.key}")
                else:
                    logger.warning(f"锁已过期或被其他进程释放: {self.key}")
            except Exception as e:
                logger.error(f"释放锁失败: {self.key}, 错误: {e}")


# 全局Redis服务实例
redis_service = None

def init_redis_service(host: str = 'localhost', port: int = 6379, db: int = 0, 
                      password: Optional[str] = None, socket_timeout: int = 5) -> RedisService:
    """初始化Redis服务"""
    global redis_service
    redis_service = RedisService(host, port, db, password, socket_timeout)
    return redis_service

def get_redis_service() -> RedisService:
    """获取Redis服务实例"""
    if not redis_service:
        raise RuntimeError("Redis服务未初始化，请先调用 init_redis_service()")
    return redis_service

@contextmanager
def get_redis_lock(key: str, timeout: int = 10):
    """获取Redis分布式锁（上下文管理器）"""
    if not redis_service:
        raise RuntimeError("Redis服务未初始化，请先调用 init_redis_service()")

    lock = RedisLock(redis_service.redis_client, key, timeout)
    try:
        lock.__enter__()
        yield lock
    finally:
        lock.__exit__(None, None, None)
