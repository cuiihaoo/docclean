"""
RocketMQ消费者基类
"""

import json
from typing import Dict, Any, Callable
from datetime import datetime

from app.config import settings
from app.core.logger import logger

from rocketmq.client import PushConsumer, ConsumeStatus

from app.constants import TOPICS, TAGS
from app.services.redis_service import get_redis_service, get_redis_lock

class BaseConsumer:
    """消费者基类"""
    
    def __init__(self, name_server: str = 'localhost:9876',
                 consumer_group: str = 'doc_cleaning_consumer_group',
                 concurrency: int = 4,
                 access_key: str = "",
                 secret_key: str = "",
                 auth_channel: str = ""):
        """初始化消费者"""
        self.name_server = name_server
        self.consumer_group = consumer_group
        self.concurrency = concurrency
        self.access_key = access_key
        self.secret_key = secret_key
        self.auth_channel = auth_channel
        self.consumer = None
        self._started = False

        # 消息处理器映射
        self.message_handlers: Dict[str, Callable] = {}
        
    def register_handler(self, topic: str, handler: Callable):
        """注册消息处理器"""
        self.message_handlers[topic] = handler
        logger.info(f"注册消息处理器: {topic}")
        
    def start(self):
        """启动消费者"""
        try:
            if self._started:
                logger.warning("消费者已经启动")
                return
                

                
            self.consumer = PushConsumer(self.consumer_group)
            self.consumer.set_name_server_address(self.name_server)
            self.consumer.set_thread_count(self.concurrency)

            # 如果配置了ACL认证信息，则设置认证
            if self.access_key and self.secret_key:
                self.consumer.set_session_credentials(
                    self.access_key,
                    self.secret_key,
                    self.auth_channel
                )
                logger.info("RocketMQ ACL认证已配置")

            # 注意：rocketmq-client-python 2.0.0 不支持设置最大重试次数
            
            # 订阅主题（包含回调函数）
            self._subscribe_topics()
            
            # 启动消费者
            self.consumer.start()
            self._started = True
            
            logger.info(f"RocketMQ消费者启动成功: {self.name_server}")
            
        except Exception as e:
            logger.error(f"启动RocketMQ消费者失败: {e}")
            raise e
    
    def shutdown(self):
        """关闭消费者"""
        try:
            if self.consumer and self._started:
                self.consumer.shutdown()
                self._started = False
                logger.info("RocketMQ消费者关闭成功")
        except Exception as e:
            logger.error(f"关闭RocketMQ消费者失败: {e}")
    
    def _subscribe_topics(self):
        """订阅主题（子类实现）"""
        raise NotImplementedError("子类必须实现 _subscribe_topics 方法")
    
    def _process_message(self, msgs):
        """处理消息"""
            
        for msg in msgs:
            try:
                # 解析消息
                message_data = self._parse_message(msg)
                if not message_data:
                    continue
                    
                # 消息幂等性检查
                if not self._check_idempotency(message_data, msg):
                    continue
                    
                # 获取处理器
                handler = self.message_handlers.get(msg.topic)
                if not handler:
                    logger.warning(f"未找到主题处理器: {msg.topic}")
                    continue
                    
                # 处理消息
                success = handler(message_data, msg)
                
                if not success:
                    logger.error(f"消息处理失败: {msg.msg_id}")
                    return ConsumeStatus.RECONSUME_LATER
                    
            except Exception as e:
                logger.error(f"处理消息异常: {msg.msg_id}, 错误: {e}")
                return ConsumeStatus.RECONSUME_LATER
        
        return ConsumeStatus.CONSUME_SUCCESS
    
    def _parse_message(self, msg) -> Dict[str, Any]:
        """解析消息"""
        try:
            message_data = json.loads(msg.body.decode('utf-8'))
            
            # 添加消息元数据
            message_data['_msg_id'] = msg.msg_id
            message_data['_topic'] = msg.topic
            message_data['_tags'] = msg.tags
            message_data['_keys'] = msg.keys
            message_data['_born_timestamp'] = getattr(msg, 'born_timestamp', None)
            message_data['_store_timestamp'] = getattr(msg, 'store_timestamp', None)
            
            return message_data
            
        except Exception as e:
            logger.error(f"解析消息失败: {msg.msg_id}, 错误: {e}")
            return {}
    
    def _check_idempotency(self, message_data: Dict[str, Any], msg) -> bool:
        """检查消息幂等性"""
        try:
            task_id = message_data.get('task_id')
            if not task_id:
                logger.warning(f"消息缺少task_id: {msg.msg_id}")
                return True  # 没有task_id的消息直接处理
                
            # 使用Redis检查幂等性
            redis_service = get_redis_service()
            if redis_service.is_message_processed(task_id, msg.msg_id):
                logger.info(f"消息已处理，跳过: {msg.msg_id}, task_id: {task_id}")
                return False
                
            # 标记消息为已处理
            if not redis_service.mark_message_processed(task_id, msg.msg_id):
                logger.warning(f"标记消息处理状态失败: {msg.msg_id}, task_id: {task_id}")
                
            return True
            
        except Exception as e:
            logger.error(f"幂等性检查失败: {msg.msg_id}, 错误: {e}")
            return True  # 出错时允许处理，避免消息丢失
    
    def _acquire_task_lock(self, task_id: str, timeout: int = 300):
        """获取任务锁"""
        try:
            return get_redis_lock(f"task:{task_id}", timeout)
        except Exception as e:
            logger.error(f"获取任务锁失败: {task_id}, 错误: {e}")
            raise e
    
    def __enter__(self):
        """上下文管理器入口"""
        self.start()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """上下文管理器出口"""
        self.shutdown()
