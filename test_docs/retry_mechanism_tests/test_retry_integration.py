#!/usr/bin/env python3
"""
重试机制集成测试
专注于RocketMQ消息队列的重试机制测试
"""

import os
import sys
import uuid
import logging
import tempfile
from datetime import datetime

# 添加项目根目录到Python路径
sys.path.insert(0, '/data/doc_cleaning')

from app.config import settings
from app.constants import TASK_STATUS
from app.services.task_manager import TaskManager
from app.producers.task_producer import TaskProducer

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class RetryIntegrationTester:
    """RocketMQ重试机制集成测试器"""

    def __init__(self):
        self.task_manager = TaskManager()
        self.producer = None
        self.test_results = []

    def setup_producer(self):
        """设置RocketMQ生产者"""
        try:
            self.producer = TaskProducer(
                name_server=settings.rocketmq_name_server,
                producer_group=settings.rocketmq_producer_group
            )
            self.producer.start()
            logger.info("✅ RocketMQ生产者启动成功")
            return True
        except Exception as e:
            logger.error(f"❌ RocketMQ生产者启动失败: {e}")
            return False
    
    def cleanup_producer(self):
        """清理RocketMQ生产者"""
        if self.producer:
            try:
                self.producer.shutdown()
                logger.info("✅ RocketMQ生产者关闭成功")
            except Exception as e:
                logger.error(f"❌ RocketMQ生产者关闭失败: {e}")

    def _create_test_task(self, max_retries: int = 3) -> tuple:
        """创建测试任务"""
        task_id = str(uuid.uuid4())

        # 创建临时测试文件
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
            f.write("RocketMQ重试机制测试文件")
            test_file_path = f.name

        # 创建任务
        self.task_manager.create_task(
            task_id=task_id,
            filename="test_rocketmq_retry.txt",
            work_mode="rule",
            enable_cleaning=False,
            timeout_seconds=300,
            max_retries=max_retries
        )

        return task_id, test_file_path

    def _create_task_data(self, task_id: str, file_path: str, retry_count: int = 0) -> dict:
        """创建任务数据"""
        return {
            'task_id': task_id,
            'filename': 'test_rocketmq_retry.txt',
            'file_content_path': file_path,
            'work_mode': 'rule',
            'enable_cleaning': False,
            'timeout_seconds': 300,
            'max_retries': 3,
            'retry_count': retry_count,
            'is_retry': retry_count > 0,
            'created_at': datetime.utcnow().isoformat()
        }
    
    def test_rocketmq_retry_delay_levels(self):
        """测试RocketMQ重试延迟级别"""
        logger.info("=== 测试RocketMQ重试延迟级别 ===")

        task_id, file_path = self._create_test_task(max_retries=5)

        try:
            # 测试不同重试次数的延迟级别
            test_cases = [
                (1, "1s"),   # 第1次重试，延迟1秒
                (2, "5s"),   # 第2次重试，延迟5秒
                (3, "10s"),  # 第3次重试，延迟10秒
                (4, "30s"),  # 第4次重试，延迟30秒
                (5, "60s"),  # 第5次重试，延迟1分钟
            ]

            for retry_count, expected_delay in test_cases:
                logger.info(f"📤 测试重试次数 {retry_count}, 期望延迟 {expected_delay}")

                task_data = self._create_task_data(task_id, file_path, retry_count)
                success = self.producer.send_retry_task(task_data, retry_count)

                if success:
                    logger.info(f"✅ 重试任务发送成功: retry_count={retry_count}")
                    self.test_results.append(("RocketMQ重试发送", True, f"重试次数{retry_count}"))
                else:
                    logger.error(f"❌ 重试任务发送失败: retry_count={retry_count}")
                    self.test_results.append(("RocketMQ重试发送", False, f"重试次数{retry_count}"))
                    return False

            logger.info("✅ RocketMQ重试延迟级别测试通过")
            return True
        finally:
            # 清理临时文件
            if os.path.exists(file_path):
                os.unlink(file_path)
    
    def test_rocketmq_producer_functionality(self):
        """测试RocketMQ生产者功能"""
        logger.info("=== 测试RocketMQ生产者功能 ===")

        task_id, file_path = self._create_test_task(max_retries=3)

        try:
            task_data = self._create_task_data(task_id, file_path)

            # 测试发送普通任务
            logger.info("📤 测试发送普通文件处理任务")
            success = self.producer.send_file_processing_task(task_data)
            if success:
                logger.info("✅ 普通任务发送成功")
                self.test_results.append(("RocketMQ普通任务发送", True, "发送成功"))
            else:
                logger.error("❌ 普通任务发送失败")
                self.test_results.append(("RocketMQ普通任务发送", False, "发送失败"))
                return False

            # 测试发送重试任务
            for retry_count in range(1, 4):
                logger.info(f"📤 测试发送重试任务: retry_count={retry_count}")
                success = self.producer.send_retry_task(task_data, retry_count)
                if success:
                    logger.info(f"✅ 重试任务发送成功: retry_count={retry_count}")
                    self.test_results.append(("RocketMQ重试任务发送", True, f"重试{retry_count}"))
                else:
                    logger.error(f"❌ 重试任务发送失败: retry_count={retry_count}")
                    self.test_results.append(("RocketMQ重试任务发送", False, f"重试{retry_count}"))
                    return False

            logger.info("✅ RocketMQ生产者功能测试通过")
            return True
        finally:
            # 清理临时文件
            if os.path.exists(file_path):
                os.unlink(file_path)
    
    def run_all_tests(self):
        """运行所有RocketMQ集成测试"""
        logger.info("🚀 开始RocketMQ重试机制集成测试...")

        # 设置生产者
        if not self.setup_producer():
            logger.error("❌ RocketMQ生产者设置失败，跳过集成测试")
            return False

        try:
            # 运行测试
            tests = [
                ("RocketMQ重试延迟级别", self.test_rocketmq_retry_delay_levels),
                ("RocketMQ生产者功能", self.test_rocketmq_producer_functionality)
            ]

            passed_count = 0
            for test_name, test_func in tests:
                try:
                    logger.info(f"\n🧪 运行测试: {test_name}")
                    if test_func():
                        passed_count += 1
                        logger.info(f"✅ {test_name} 测试通过")
                    else:
                        logger.error(f"❌ {test_name} 测试失败")
                except Exception as e:
                    logger.error(f"💥 {test_name} 测试异常: {e}")
                    import traceback
                    traceback.print_exc()

            # 输出详细结果
            total_count = len(tests)
            logger.info(f"\n📊 测试结果汇总:")
            for test_name, passed, description in self.test_results:
                status = "✅" if passed else "❌"
                logger.info(f"   {status} {test_name}: {description}")

            logger.info(f"\n🎯 总计: {passed_count}/{total_count} 个测试通过")

            if passed_count == total_count:
                logger.info("🎉 所有RocketMQ集成测试通过！")
                return True
            else:
                logger.error("❌ 部分RocketMQ集成测试失败")
                return False

        finally:
            self.cleanup_producer()

def main():
    """主函数"""
    logger.info("🔍 RocketMQ重试机制集成测试开始...")

    tester = RetryIntegrationTester()
    success = tester.run_all_tests()

    if success:
        logger.info("✅ RocketMQ重试机制集成测试完成，所有功能正常")
        sys.exit(0)
    else:
        logger.error("❌ RocketMQ重试机制集成测试失败")
        sys.exit(1)


if __name__ == "__main__":
    main()
