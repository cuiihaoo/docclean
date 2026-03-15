#!/usr/bin/env python3
"""
启动异步消费者服务脚本
"""

import sys
import os
import logging
import signal
import time

# 添加项目根目录到Python路径
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def signal_handler(signum, frame):
    """信号处理器"""
    logger = logging.getLogger(__name__)
    logger.info(f"接收到信号 {signum}，正在关闭消费者...")
    sys.exit(0)

def warmup_consumer(consumer):
    """预热消费者服务"""
    logger = logging.getLogger(__name__)
    logger.info("🔥 开始预热消费者服务...")

    try:
        # 等待消费者完全启动
        logger.info("等待消费者完全启动...")
        time.sleep(3)

        # 使用消费者自己的重试生产者发送预热消息
        if not hasattr(consumer, '_retry_producer') or not consumer._retry_producer:
            logger.warning("⚠️ 消费者重试生产者未初始化，跳过预热")
            return

        warmup_task_data = {
            'task_id': f'warmup-{int(time.time())}',
            'filename': 'warmup.txt',
            'file_content_path': '/tmp/warmup_consumer.txt',
            'work_mode': 'rule',
            'enable_cleaning': False,
            'timeout_seconds': 30,
            'max_retries': 1,
            'is_warmup': True  # 标记为预热消息
        }

        # 创建临时预热文件
        with open('/tmp/warmup_consumer.txt', 'w', encoding='utf-8') as f:
            f.write('warmup test content for consumer')

        logger.info("发送预热消息...")
        success = consumer._retry_producer.send_file_processing_task(warmup_task_data)

        if success:
            logger.info("✅ 预热消息发送成功，等待处理...")
            # 等待预热消息被处理
            time.sleep(5)
            logger.info("🎉 消费者预热完成")
        else:
            logger.warning("⚠️ 预热消息发送失败，但不影响正常运行")

    except Exception as e:
        logger.error(f"❌ 消费者预热失败: {e}")
        logger.info("预热失败不影响正常运行，继续启动...")
    finally:
        # 清理预热文件
        try:
            import os
            os.remove('/tmp/warmup_consumer.txt')
            logger.info("清理预热文件完成")
        except Exception as cleanup_error:
            logger.debug(f"清理预热文件失败: {cleanup_error}")

def main():
    """启动消费者服务"""
    # 配置日志
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    logger = logging.getLogger(__name__)
    logger.info("正在启动异步消费者服务...")
    
    # 注册信号处理器
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    try:
        # 初始化服务
        from app.config import settings
        from app.services.redis_service import init_redis_service
        from app.services.file_storage_service import init_file_storage_service
        from app.services.temp_path_service import init_temp_path_service
        from app.consumers.file_processing_consumer import init_file_processing_consumer
        
        # 初始化Redis服务
        init_redis_service(
            host=settings.redis_host,
            port=settings.redis_port,
            db=settings.redis_db,
            password=settings.redis_password,
            socket_timeout=settings.redis_socket_timeout
        )
        logger.info("Redis服务初始化完成")

        # 初始化统一临时路径服务
        init_temp_path_service(settings.unified_temp_path)
        logger.info("统一临时路径服务初始化完成")

        # 初始化文件存储服务（支持NAS和OSS）
        init_file_storage_service(config=settings)
        logger.info(f"文件存储服务初始化完成: {settings.storage_type}")
        
        # 初始化并启动消费者
        consumer = init_file_processing_consumer(
            name_server=settings.rocketmq_name_server,
            consumer_group=settings.rocketmq_consumer_group,
            concurrency=settings.max_concurrent_tasks,
            access_key=settings.rocketmq_access_key,
            secret_key=settings.rocketmq_secret_key,
            auth_channel=settings.rocketmq_auth_channel
        )

        # 启动消费者
        consumer.start()

        # 🔥 新增：消费者预热机制
        warmup_consumer(consumer)

        logger.info("消费者服务启动成功，等待消息...")

        # 保持运行
        while True:
            time.sleep(1)
            
    except KeyboardInterrupt:
        logger.info("接收到中断信号，正在关闭...")
    except Exception as e:
        logger.error(f"启动消费者服务失败: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
