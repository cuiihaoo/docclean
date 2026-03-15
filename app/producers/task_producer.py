"""
RocketMQ任务生产者
"""

import json
from datetime import datetime
from typing import Dict, Any, Optional

from app.core.logger import logger

from rocketmq.client import Producer, Message

from app.constants import TOPICS, TAGS, WORK_MODE_MAPPING, ROCKETMQ_DELAY_LEVELS
from app.schemas.task import FileProcessingMessage

class TaskProducer:
    """任务生产者"""

    def __init__(self, name_server: str = 'localhost:9876',
                 producer_group: str = 'doc_cleaning_producer_group',
                 access_key: str = "",
                 secret_key: str = "",
                 auth_channel: str = ""):
        """初始化生产者"""
        self.name_server = name_server
        self.producer_group = producer_group
        self.access_key = access_key
        self.secret_key = secret_key
        self.auth_channel = auth_channel
        self.producer = None
        self._started = False
        
    def start(self):
        """启动生产者"""
        try:
            if self._started:
                logger.warning("生产者已经启动")
                return

            self.producer = Producer(self.producer_group)
            self.producer.set_name_server_address(self.name_server)

            # 如果配置了ACL认证信息，则设置认证
            if self.access_key and self.secret_key:
                self.producer.set_session_credentials(
                    self.access_key,
                    self.secret_key,
                    self.auth_channel
                )
                logger.info("RocketMQ ACL认证已配置")

            self.producer.start()
            self._started = True

            logger.info(f"RocketMQ生产者启动成功: {self.name_server}")

        except Exception as e:
            logger.error(f"启动RocketMQ生产者失败: {e}")
            raise e
    
    def shutdown(self):
        """关闭生产者"""
        try:
            if self.producer and self._started:
                self.producer.shutdown()
                self._started = False
                logger.info("RocketMQ生产者关闭成功")
        except Exception as e:
            logger.error(f"关闭RocketMQ生产者失败: {e}")
    
    def send_file_processing_task(self, task_data: Dict[str, Any]) -> bool:
        """发送文件处理任务"""
        try:
            if not self._started:
                self.start()
                
            # 获取工作模式对应的标签
            work_mode = task_data.get('work_mode', 'rule')
            tag = TAGS.get(WORK_MODE_MAPPING.get(work_mode, 'RULE_MODE'), TAGS['RULE_MODE'])
            
            # 创建消息
            message_body = json.dumps(task_data, ensure_ascii=False, default=str)
            message = Message(TOPICS['FILE_PROCESSING'])
            message.set_tags(tag)
            message.set_keys(task_data['task_id'])
            message.set_body(message_body.encode('utf-8'))
            
            # 设置消息属性
            message.set_property('task_id', task_data['task_id'])
            message.set_property('work_mode', work_mode)
            message.set_property('filename', task_data.get('filename', ''))
            message.set_property('created_at', datetime.utcnow().isoformat())
            
            # 发送消息
            result = self.producer.send_sync(message)
            
            if result.status == 0:  # 发送成功
                logger.info(f"文件处理任务发送成功: {task_data['task_id']}, msg_id: {result.msg_id}")
                return True
            else:
                logger.error(f"文件处理任务发送失败: {task_data['task_id']}, status: {result.status}")
                return False
                
        except Exception as e:
            logger.error(f"发送文件处理任务失败: {task_data.get('task_id', 'unknown')}, 错误: {e}")
            return False
    
    def send_retry_task(self, task_data: Dict[str, Any], retry_count: int) -> bool:
        """发送重试任务（使用延迟消息）"""
        try:
            if not self._started:
                self.start()
                
            # 获取工作模式对应的标签
            work_mode = task_data.get('work_mode', 'rule')
            tag = TAGS.get(WORK_MODE_MAPPING.get(work_mode, 'RULE_MODE'), TAGS['RULE_MODE'])
            
            # 添加重试信息
            retry_task_data = task_data.copy()
            retry_task_data['retry_count'] = retry_count
            retry_task_data['is_retry'] = True
            retry_task_data['retry_time'] = datetime.utcnow().isoformat()
            
            # 创建延迟消息
            message_body = json.dumps(retry_task_data, ensure_ascii=False, default=str)
            message = Message(TOPICS['FILE_PROCESSING'])
            message.set_tags(tag)
            message.set_keys(task_data['task_id'])
            message.set_body(message_body.encode('utf-8'))
            
            # 设置延迟级别：重试次数越多，延迟越长，最大5分钟
            delay_level = min(retry_count + 1, 9)  # 1s, 5s, 10s, 30s, 1m, 2m, 3m, 4m, 5m
            message.set_delay_time_level(delay_level)
            
            # 设置消息属性
            message.set_property('task_id', task_data['task_id'])
            message.set_property('work_mode', work_mode)
            message.set_property('retry_count', str(retry_count))
            message.set_property('delay_level', str(delay_level))
            message.set_property('delay_seconds', str(ROCKETMQ_DELAY_LEVELS.get(delay_level, 60)))
            
            # 发送延迟消息
            result = self.producer.send_sync(message)
            
            if result.status == 0:
                delay_seconds = ROCKETMQ_DELAY_LEVELS.get(delay_level, 60)
                logger.info(f"重试任务发送成功: {task_data['task_id']}, 重试次数: {retry_count}, 延迟: {delay_seconds}s")
                return True
            else:
                logger.error(f"重试任务发送失败: {task_data['task_id']}, status: {result.status}")
                return False
                
        except Exception as e:
            logger.error(f"发送重试任务失败: {task_data.get('task_id', 'unknown')}, 错误: {e}")
            return False
    
    def send_monitoring_message(self, message_type: str, data: Dict[str, Any]) -> bool:
        """发送监控消息"""
        try:
            if not self._started:
                self.start()
                
            # 创建监控消息
            monitoring_data = {
                'type': message_type,
                'timestamp': datetime.utcnow().isoformat(),
                'data': data
            }
            
            message_body = json.dumps(monitoring_data, ensure_ascii=False, default=str)
            message = Message(TOPICS['TASK_MONITORING'])
            message.set_tags(TAGS.get('TIMEOUT_CHECK', 'monitoring'))
            message.set_keys(f"{message_type}_{datetime.utcnow().timestamp()}")
            message.set_body(message_body.encode('utf-8'))
            
            # 设置消息属性
            message.set_property('message_type', message_type)
            message.set_property('timestamp', monitoring_data['timestamp'])
            
            # 发送消息
            result = self.producer.send_sync(message)
            
            if result.status == 0:
                logger.debug(f"监控消息发送成功: {message_type}")
                return True
            else:
                logger.error(f"监控消息发送失败: {message_type}, status: {result.status}")
                return False
                
        except Exception as e:
            logger.error(f"发送监控消息失败: {message_type}, 错误: {e}")
            return False
    
    def __enter__(self):
        """上下文管理器入口"""
        self.start()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """上下文管理器出口"""
        self.shutdown()


# 全局生产者实例
task_producer = None

def init_task_producer(name_server: str = 'localhost:9876',
                      producer_group: str = 'doc_cleaning_producer_group',
                      access_key: str = "",
                      secret_key: str = "",
                      auth_channel: str = "") -> TaskProducer:
    """初始化任务生产者"""
    global task_producer
    task_producer = TaskProducer(name_server, producer_group, access_key, secret_key, auth_channel)
    return task_producer

def get_task_producer() -> TaskProducer:
    """获取任务生产者实例"""
    if not task_producer:
        raise RuntimeError("任务生产者未初始化，请先调用 init_task_producer()")
    return task_producer
