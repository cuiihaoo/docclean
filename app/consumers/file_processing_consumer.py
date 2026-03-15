"""
文件处理消费者
"""

from typing import Dict, Any
from datetime import datetime
from pathlib import Path

from .base_consumer import BaseConsumer
from app.constants import TOPICS, TAGS, TASK_STATUS
from app.services.task_manager import TaskManager
from app.services.file_storage_service import get_file_storage_service
from app.services.temp_path_service import get_temp_path_service
from app.services.redis_service import get_redis_service
from app.workers.pdf_worker import get_pdf_processor_pool, shutdown_global_pdf_pool
from app.config import settings

from app.core.logger import logger

class FileProcessingConsumer(BaseConsumer):
    """文件处理消费者"""
    
    def __init__(self, name_server: str = 'localhost:9876',
                 consumer_group: str = 'doc_cleaning_consumer_group',
                 concurrency: int = 4,
                 access_key: str = "",
                 secret_key: str = "",
                 auth_channel: str = ""):
        """初始化文件处理消费者"""
        super().__init__(name_server, consumer_group, concurrency, access_key, secret_key, auth_channel)

        # 初始化服务
        self.task_manager = TaskManager()

        # 初始化PDF处理进程池
        self.pdf_processor = get_pdf_processor_pool(
            max_workers=settings.pdf_pool_max_workers,
            maxtasksperchild=settings.pdf_pool_maxtasksperchild
        )
        logger.info(f"PDF处理进程池初始化完成: {settings.pdf_pool_max_workers} 个工作进程")

        # 初始化共享的重试生产者
        self._retry_producer = None
        self._init_retry_producer()

        # 注册消息处理器
        self.register_handler(TOPICS['FILE_PROCESSING'], self._handle_file_processing)
        self.register_handler(TOPICS['TASK_MONITORING'], self._handle_monitoring)

    def _init_retry_producer(self):
        """初始化重试生产者"""
        try:
            from app.producers.task_producer import TaskProducer

            self._retry_producer = TaskProducer(
                name_server=settings.rocketmq_name_server,
                producer_group=f"{settings.rocketmq_producer_group}_retry",
                access_key=settings.rocketmq_access_key,
                secret_key=settings.rocketmq_secret_key,
                auth_channel=settings.rocketmq_auth_channel
            )
            self._retry_producer.start()
            logger.info("重试生产者初始化成功")

        except Exception as e:
            logger.error(f"初始化重试生产者失败: {e}")
            self._retry_producer = None

    def _subscribe_topics(self):
        """订阅主题"""
        # 只订阅文件处理主题，使用简化的回调函数
        self.consumer.subscribe(TOPICS['FILE_PROCESSING'], self._message_callback)
        logger.info("主题订阅完成")

    def _message_callback(self, msg):
        """消息回调函数"""
        from rocketmq.client import ConsumeStatus

        try:
            logger.info(f"接收到消息: {msg.id}, 主题: {msg.topic}, 标签: {msg.tags}")

            # 解析消息
            message_data = self._parse_message(msg)
            if not message_data:
                logger.error(f"消息解析失败: {msg.id}")
                return ConsumeStatus.RECONSUME_LATER

            # 发送消费者确认信号（用于预热验证）
            task_id = message_data.get('task_id')
            if task_id:
                try:
                    from app.services.redis_service import get_redis_service
                    redis_service = get_redis_service()
                    redis_service.redis_client.setex(f"task_confirmed:{task_id}", 60, "1")
                    logger.debug(f"已确认接收任务: {task_id}")
                except Exception as e:
                    logger.debug(f"发送确认信号失败: {e}")  # 不影响正常处理

            # 消息幂等性检查
            if not self._check_idempotency(message_data, msg):
                logger.info(f"消息已处理，跳过: {msg.id}")
                return ConsumeStatus.CONSUME_SUCCESS

            # 处理文件处理消息
            if msg.topic == TOPICS['FILE_PROCESSING']:
                success = self._handle_file_processing(message_data, msg)
                if success:
                    logger.info(f"消息处理成功: {msg.id}")
                    return ConsumeStatus.CONSUME_SUCCESS
                else:
                    logger.error(f"消息处理失败: {msg.id}")
                    return ConsumeStatus.RECONSUME_LATER
            else:
                logger.warning(f"未知主题: {msg.topic}")
                return ConsumeStatus.CONSUME_SUCCESS

        except Exception as e:
            logger.error(f"处理消息异常: {msg.id}, 错误: {e}")
            import traceback
            traceback.print_exc()
            return ConsumeStatus.RECONSUME_LATER

    def _parse_message(self, msg):
        """解析消息"""
        try:
            import json
            message_body = msg.body.decode('utf-8')
            message_data = json.loads(message_body)
            return message_data
        except Exception as e:
            logger.error(f"解析消息失败: {msg.id}, 错误: {e}")
            return None

    def _check_idempotency(self, message_data: Dict[str, Any], msg) -> bool:
        """检查消息幂等性"""
        try:
            task_id = message_data.get('task_id')
            if not task_id:
                logger.warning(f"消息缺少task_id: {msg.id}")
                return True  # 没有task_id的消息直接处理

            # 使用Redis检查幂等性
            from app.services.redis_service import get_redis_service
            redis_service = get_redis_service()
            if redis_service.is_message_processed(task_id, msg.id):
                logger.info(f"消息已处理，跳过: {msg.id}, task_id: {task_id}")
                return False

            # 标记消息为已处理
            if not redis_service.mark_message_processed(task_id, msg.id):
                logger.warning(f"标记消息处理状态失败: {msg.id}, task_id: {task_id}")

            return True

        except Exception as e:
            logger.error(f"幂等性检查失败: {msg.id}, 错误: {e}")
            return True  # 出错时允许处理，避免消息丢失

    def _acquire_task_lock(self, task_id: str, task_timeout: int):
        """获取任务锁，超时时间基于任务超时计算"""
        try:
            from app.services.redis_service import get_redis_lock
            from app.config import settings
            
            timeouts = settings.calculate_timeouts(task_timeout)
            lock_timeout = timeouts['consumer_lock_timeout']
            logger.debug(f"任务{task_id}锁超时: {lock_timeout}秒 (基于任务超时{task_timeout}秒计算)")
            
            return get_redis_lock(f"task:{task_id}", lock_timeout)
        except Exception as e:
            logger.error(f"获取任务锁失败: {task_id}, 错误: {e}")
            raise e

    def _handle_file_processing(self, message_data: Dict[str, Any], msg) -> bool:
        """处理文件处理消息"""
        task_id = message_data.get('task_id')
        if not task_id:
            logger.error(f"消息缺少task_id: {msg.msg_id}")
            return False

        # 检查是否为预热消息
        if message_data.get('is_warmup', False):
            logger.info(f"🔥 处理预热消息: {task_id}")
            try:
                # 简单处理预热消息，验证消息通道正常
                import os
                warmup_file = message_data.get('file_content_path')
                if warmup_file and os.path.exists(warmup_file):
                    logger.info(f"预热消息处理成功，消息通道正常: {task_id}")
                else:
                    logger.info(f"预热消息处理完成: {task_id}")
                return True
            except Exception as e:
                logger.error(f"预热消息处理失败: {task_id}, 错误: {e}")
                return False

        try:
            # 获取任务超时设置
            task_timeout = message_data.get('timeout_seconds', settings.default_task_timeout)
            
            # 获取任务锁，防止并发处理
            with self._acquire_task_lock(task_id, task_timeout):
                # 检查任务是否已经在处理中
                task = self.task_manager.get_task(task_id)
                if not task:
                    logger.error(f"任务不存在: {task_id}")
                    return False

                if task['status'] != TASK_STATUS['PENDING']:
                    logger.info(f"任务已在处理中或已完成: {task_id}, 状态: {task['status']}")
                    return True

                # 处理文件任务
                return self._process_file_task(message_data)

        except Exception as e:
            logger.error(f"处理文件任务失败: {task_id}, 错误: {e}")

            # 检查是否需要重试
            return self._handle_task_failure(task_id, message_data, str(e))

    def _handle_task_failure(self, task_id: str, message_data: Dict[str, Any], error_message: str) -> bool:
        """处理任务失败，决定是否重试"""
        try:
            # 获取任务信息
            task = self.task_manager.get_task(task_id)
            if not task:
                logger.error(f"任务不存在，无法处理失败: {task_id}")
                return False

            # 获取当前重试次数和最大重试次数
            current_retry_count = message_data.get('retry_count', 0)
            max_retries = task.get('max_retries', 3)

            logger.info(f"任务失败: {task_id}, 当前重试次数: {current_retry_count}, 最大重试次数: {max_retries}")

            # 检查是否超过最大重试次数
            if current_retry_count >= max_retries:
                # 超过最大重试次数，标记为最终失败
                self.task_manager.update_task_status(
                    task_id,
                    TASK_STATUS['FAILED'],
                    error_message=error_message,
                    retry_count=current_retry_count,
                    message=f"处理失败，已达到最大重试次数({max_retries})"
                )
                logger.error(f"任务最终失败: {task_id}, 已达到最大重试次数({max_retries})")
                return True  # 返回True表示消息处理完成，不再重试

            # 发送重试任务
            retry_count = current_retry_count + 1
            if self._send_retry_task(message_data, retry_count):
                # 更新任务重试信息
                self.task_manager.update_task_status(
                    task_id,
                    TASK_STATUS['PENDING'],
                    error_message=error_message,
                    retry_count=retry_count,
                    message=f"处理失败，准备第{retry_count}次重试"
                )
                logger.info(f"任务重试已发送: {task_id}, 重试次数: {retry_count}")
                return True  # 返回True表示消息处理完成，重试任务已发送
            else:
                # 重试任务发送失败，标记为失败
                self.task_manager.update_task_status(
                    task_id,
                    TASK_STATUS['FAILED'],
                    error_message=f"重试任务发送失败: {error_message}",
                    retry_count=current_retry_count,
                    message="重试任务发送失败"
                )
                logger.error(f"重试任务发送失败: {task_id}")
                return False  # 返回False让RocketMQ重试

        except Exception as e:
            logger.error(f"处理任务失败逻辑异常: {task_id}, 错误: {e}")
            return False

    def _send_retry_task(self, task_data: Dict[str, Any], retry_count: int) -> bool:
        """发送重试任务"""
        task_id = task_data.get('task_id', 'unknown')
        try:
            # 使用共享的重试生产者
            if not self._retry_producer:
                logger.error(f"重试生产者未初始化: {task_id}")
                return False

            # 发送重试任务
            result = self._retry_producer.send_retry_task(task_data, retry_count)

            if result:
                logger.info(f"重试任务发送成功: {task_id}, 重试次数: {retry_count}")
            else:
                logger.error(f"重试任务发送失败: {task_id}, 重试次数: {retry_count}")

            return result

        except Exception as e:
            logger.error(f"发送重试任务异常: {task_id}, 错误: {e}")
            return False

    def _process_file_task(self, task_data: Dict[str, Any]) -> bool:
        """处理单个文件任务"""
        task_id = task_data['task_id']
        filename = task_data['filename']
        file_path = task_data['file_content_path']
        work_mode = task_data['work_mode']
        enable_cleaning = task_data.get('enable_cleaning', False)

        try:
            logger.info(f"开始处理文件任务: {task_id}, 文件: {filename}, 模式: {work_mode}")

            # 更新任务状态为处理中
            self.task_manager.update_task_status(
                task_id,
                TASK_STATUS['PROCESSING'],
                started_at=datetime.utcnow(),
                message="开始处理文件"
            )

            # 调用真实的文件处理逻辑
            result_dir = self._process_file_with_cleaner(file_path, work_mode, enable_cleaning, task_id, task_data)

            # 获取文件存储服务
            file_service = get_file_storage_service()

            # 将结果打包为ZIP
            result_zip_path = file_service.save_result_zip(
                task_id=task_id,
                result_dir=Path(result_dir),
                filename=filename
            )

            # 更新任务状态为完成
            self.task_manager.update_task_status(
                task_id,
                TASK_STATUS['COMPLETED'],
                progress=100,
                completed_at=datetime.utcnow(),
                result_file_path=result_zip_path,
                message="处理完成"
            )

            # 清理临时文件
            file_service.cleanup_temp_files(task_id)

            logger.info(f"文件任务处理完成: {task_id}")
            return True

        except Exception as e:
            logger.error(f"处理文件任务失败: {task_id}, 错误: {e}")
            raise e

    def _process_file_with_cleaner(self, file_path: str, work_mode: str,
                                 enable_cleaning: bool, task_id: str, task_data: Dict[str, Any]) -> str:
        """使用PDF进程池处理文件"""
        try:
            logger.info(f"开始处理文件: {file_path}, 模式: {work_mode}, 清洗: {enable_cleaning}")

            # 使用统一临时路径服务创建处理目录
            temp_service = get_temp_path_service()
            temp_output_dir = temp_service.get_processing_path(task_id, "async_result")

            # 更新进度：提交到处理进程池
            self.task_manager.update_task_status(
                task_id,
                TASK_STATUS['PROCESSING'],
                progress=20,
                message="提交到PDF处理进程池"
            )

            # 所有文件都使用PDF进程池处理，因为大部分文件最终都会涉及PyMuPDF
            logger.info(f"使用PDF进程池处理文件: {file_path}")

            # 获取任务的超时设置，优先使用任务指定的超时时间
            task_timeout = task_data.get('timeout_seconds', settings.default_task_timeout)
            timeouts = settings.calculate_timeouts(task_timeout)
            pdf_timeout = timeouts['pdf_pool_timeout']
            
            logger.info(f"任务{task_id}超时配置: 任务超时={task_timeout}秒, PDF处理超时={pdf_timeout}秒")

            # 提交到PDF进程池处理
            enable_image_caption = task_data.get('enable_image_caption', False)
            result = self.pdf_processor.submit_task(
                file_path=file_path,
                work_mode=work_mode,
                enable_cleaning=enable_cleaning,
                output_dir=str(temp_output_dir),
                timeout=pdf_timeout,  # 使用计算出的PDF处理超时
                task_id=task_id,
                enable_image_caption=enable_image_caption
            )

            # 更新进度：处理完成
            self.task_manager.update_task_status(
                task_id,
                TASK_STATUS['PROCESSING'],
                progress=90,
                message=f"文件处理完成，耗时: {result['processing_time']['total_duration']}s"
            )

            logger.info(f"文件处理完成: {file_path}, 结果目录: {temp_output_dir}")
            return str(temp_output_dir)

        except Exception as e:
            logger.error(f"文件处理失败: {file_path}, 错误: {e}")
            raise e

    def _handle_monitoring(self, message_data: Dict[str, Any], msg) -> bool:
        """处理监控消息"""
        message_type = message_data.get('type', 'unknown')

        try:
            if message_type == 'cleanup':
                return self._handle_cleanup(message_data)
            else:
                logger.warning(f"未知的监控消息类型: {message_type}")
                return True

        except Exception as e:
            logger.error(f"处理监控消息失败: {message_type}, 错误: {e}")
            return False

    def _handle_cleanup(self, message_data: Dict[str, Any]) -> bool:
        """处理清理任务"""
        try:
            # 清理过期任务
            deleted_count = self.task_manager.cleanup_expired_tasks()

            # 清理过期结果文件
            file_service = get_file_storage_service()
            file_deleted_count = file_service.cleanup_expired_results()

            # 清理过期的随机临时目录
            temp_service = get_temp_path_service()
            temp_deleted_count = temp_service.cleanup_expired_temp_dirs(settings.temp_cleanup_hours)

            logger.info(f"清理完成: 删除 {deleted_count} 个任务, {file_deleted_count} 个结果目录, {temp_deleted_count} 个临时目录")
            return True

        except Exception as e:
            logger.error(f"清理任务失败: {e}")
            return False

    def shutdown(self):
        """关闭消费者和相关资源"""
        try:
            logger.info("开始关闭文件处理消费者...")

            # 关闭重试生产者
            if hasattr(self, '_retry_producer') and self._retry_producer:
                logger.info("关闭重试生产者...")
                self._retry_producer.shutdown()

            # 关闭PDF进程池
            if hasattr(self, 'pdf_processor') and self.pdf_processor:
                logger.info("关闭PDF处理进程池...")
                self.pdf_processor.shutdown(timeout=settings.pdf_pool_shutdown_timeout)

            # 调用父类的关闭方法
            super().shutdown()

            logger.info("文件处理消费者关闭完成")

        except Exception as e:
            logger.error(f"关闭文件处理消费者时出错: {e}")
            raise


# 全局消费者实例
file_processing_consumer = None

def init_file_processing_consumer(name_server: str = 'localhost:9876',
                                consumer_group: str = 'doc_cleaning_consumer_group',
                                concurrency: int = 4,
                                access_key: str = "",
                                secret_key: str = "",
                                auth_channel: str = "") -> FileProcessingConsumer:
    """初始化文件处理消费者"""
    global file_processing_consumer
    file_processing_consumer = FileProcessingConsumer(name_server, consumer_group, concurrency, access_key, secret_key, auth_channel)
    return file_processing_consumer

def get_file_processing_consumer() -> FileProcessingConsumer:
    """获取文件处理消费者实例"""
    if not file_processing_consumer:
        raise RuntimeError("文件处理消费者未初始化，请先调用 init_file_processing_consumer()")
    return file_processing_consumer
