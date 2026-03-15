#!/usr/bin/env python3
"""
消息队列单元测试
"""

import unittest
import uuid
import time
import logging
import threading
from datetime import datetime

from app.producers.task_producer import init_task_producer, get_task_producer
from app.consumers.file_processing_consumer import init_file_processing_consumer
from app.services.task_manager import TaskManager
from app.services.redis_service import init_redis_service
from app.services.file_storage_service import init_file_storage_service
from app.constants import TASK_STATUS

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class TestMessageQueue(unittest.TestCase):
    """消息队列测试类"""

    def test_producer_only(self):
        """仅测试生产者功能（不依赖RocketMQ服务）"""
        logger.info("开始测试生产者功能")
        
        # 初始化生产者
        producer = init_task_producer()
        logger.info("生产者初始化成功")
        
        # 创建测试任务数据
        test_task_id = str(uuid.uuid4())
        task_data = {
            'task_id': test_task_id,
            'filename': 'test_document.pdf',
            'file_content_path': '/tmp/test.pdf',
            'work_mode': 'rule',
            'enable_cleaning': False,
            'timeout_seconds': 300,
            'max_retries': 3,
            'created_at': datetime.utcnow()
        }
        
        logger.info(f"创建测试任务数据: {test_task_id}")
        
        # 测试发送文件处理任务
        try:
            success = producer.send_file_processing_task(task_data)
            if success:
                logger.info("文件处理任务发送成功")
            else:
                logger.warning("文件处理任务发送失败")
        except Exception as e:
            logger.error(f"发送任务失败: {e}")
            raise

        # 测试发送重试任务
        try:
            retry_count = 1  # 第一次重试
            retry_success = producer.send_retry_task(task_data, retry_count)
            if retry_success:
                logger.info("重试任务发送成功")
            else:
                logger.warning("重试任务发送失败")
        except Exception as e:
            logger.error(f"发送重试任务失败: {e}")
            raise
        
        # 测试获取生产者实例
        producer_instance = get_task_producer()
        self.assertIsNotNone(producer_instance)
        logger.info("生产者实例获取成功")
        
        logger.info("生产者功能测试完成")

    def test_consumer_initialization(self):
        """测试消费者初始化"""
        logger.info("开始测试消费者初始化")
        
        # 初始化依赖服务
        init_redis_service()
        init_file_storage_service()
        
        # 初始化消费者
        consumer = init_file_processing_consumer()
        logger.info("消费者初始化成功")
        
        # 测试消费者配置
        logger.info(f"消费者组: {consumer.consumer_group}")
        logger.info(f"NameServer: {consumer.name_server}")
        logger.info(f"并发数: {consumer.concurrency}")
        
        # 测试消息处理器注册
        handler_count = len(consumer.message_handlers)
        logger.info(f"已注册 {handler_count} 个消息处理器")
        
        self.assertIsNotNone(consumer)
        logger.info("消费者初始化测试完成")

    def test_task_flow_simulation(self):
        """测试完整的任务流程"""
        logger.info("开始测试完整任务流程")
        
        # 初始化所有服务
        producer = init_task_producer()
        init_redis_service()
        init_file_storage_service()
        consumer = init_file_processing_consumer()
        
        # 创建测试任务
        test_task_id = str(uuid.uuid4())
        task_data = {
            'task_id': test_task_id,
            'filename': 'flow_test.pdf',
            'file_content_path': '/tmp/flow_test.pdf',
            'work_mode': 'rule',
            'enable_cleaning': False,
            'timeout_seconds': 300,
            'max_retries': 3,
            'created_at': datetime.utcnow()
        }
        
        logger.info(f"创建测试任务: {test_task_id}")
        
        # 生产者发送任务
        try:
            send_result = producer.send_file_processing_task(task_data)
            logger.info(f"任务发送结果: {send_result}")
        except Exception as e:
            logger.error(f"任务发送失败: {e}")
            raise
        
        # 验证服务初始化
        self.assertIsNotNone(producer)
        self.assertIsNotNone(consumer)
        
        logger.info("任务流程模拟测试完成")

if __name__ == '__main__':
    unittest.main()
