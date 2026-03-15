#!/usr/bin/env python3
"""
系统集成测试 - 集成版本
包含测试用例和运行脚本功能
"""

import unittest
import time
import uuid
import tempfile
import threading
import sys
import os
import argparse
from pathlib import Path

# 添加项目根目录到Python路径
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from app.services.task_manager import TaskManager
from app.services.redis_service import RedisService, init_redis_service
from app.services.file_storage_service import FileStorageService, init_file_storage_service
from app.constants import TASK_STATUS

def check_prerequisites():
    """检查运行前提条件"""
    print("🔍 检查运行前提条件...")
    
    # 检查数据库连接（开发环境配置）
    try:
        import mysql.connector
        conn = mysql.connector.connect(
            host="localhost",
            port=3307,  # 开发环境MySQL端口
            user="root",
            password="password",
            database="doc_cleaning_dev"  # 开发环境数据库
        )
        conn.close()
        print("✅ 数据库连接正常")
    except Exception as e:
        print(f"❌ 数据库连接失败: {e}")
        return False
    
    # 检查Redis连接
    try:
        import redis
        r = redis.Redis(host="localhost", port=6380, db=0)  # 开发环境Redis端口
        r.ping()
        print("✅ Redis连接正常")
    except Exception as e:
        print(f"❌ Redis连接失败: {e}")
        return False
    
    print("✅ 前提条件检查通过")
    return True

class TestSystemIntegration(unittest.TestCase):
    """系统集成测试"""

    @classmethod
    def setUpClass(cls):
        """测试类初始化"""
        if not check_prerequisites():
            raise unittest.SkipTest("前提条件不满足，跳过集成测试")

    def setUp(self):
        """测试设置"""
        # 开发环境数据库配置
        database_url = "mysql+pymysql://root:password@localhost:3307/doc_cleaning_dev"
        self.task_manager = TaskManager(database_url)

        # 初始化Redis服务（开发环境配置）
        self.redis_service = init_redis_service(host="localhost", port=6380, db=0)
        
        # 初始化统一临时路径服务
        from app.services.temp_path_service import init_temp_path_service
        init_temp_path_service("/tmp/test_unified_temp")

        # 初始化文件存储服务
        init_file_storage_service()
        self.file_storage = FileStorageService()

    def tearDown(self):
        """测试后清理"""
        self.task_manager.close_session()
    
    def test_task_lifecycle(self):
        """测试任务完整生命周期"""
        task_id = str(uuid.uuid4())
        filename = "integration_test.txt"
        
        # 1. 创建任务
        task_data = self.task_manager.create_task(
            task_id=task_id,
            filename=filename,
            work_mode="rule",
            enable_cleaning=False,
            timeout_seconds=300,
            max_retries=3
        )
        
        self.assertIsNotNone(task_data)
        self.assertEqual(task_data["id"], task_id)
        self.assertEqual(task_data["status"], TASK_STATUS['PENDING'])
        
        # 2. 更新任务状态为处理中
        success = self.task_manager.update_task_status(
            task_id=task_id,
            status=TASK_STATUS['PROCESSING'],
            progress=50,
            message="处理中..."
        )
        self.assertTrue(success)

        # 3. 查询任务状态
        task = self.task_manager.get_task(task_id)
        self.assertIsNotNone(task)
        self.assertEqual(task["status"], TASK_STATUS['PROCESSING'])
        self.assertEqual(task["progress"], 50)

        # 4. 完成任务
        success = self.task_manager.update_task_status(
            task_id=task_id,
            status=TASK_STATUS['COMPLETED'],
            progress=100,
            message="处理完成",
            result_file_path="/tmp/test_results/result.zip"
        )
        self.assertTrue(success)

        # 5. 验证最终状态
        final_task = self.task_manager.get_task(task_id)
        self.assertEqual(final_task["status"], TASK_STATUS['COMPLETED'])
        self.assertEqual(final_task["progress"], 100)
        self.assertIsNotNone(final_task["result_file_path"])

    def test_concurrent_processing(self):
        """测试并发处理能力"""
        task_ids = [str(uuid.uuid4()) for _ in range(3)]
        results = {}
        
        def process_task(task_id):
            """模拟任务处理"""
            try:
                # 创建任务
                task_data = self.task_manager.create_task(
                    task_id=task_id,
                    filename=f"concurrent_test_{task_id[:8]}.txt",
                    work_mode="rule",
                    enable_cleaning=False
                )
                
                # 模拟处理过程
                time.sleep(0.1)
                
                # 更新状态
                self.task_manager.update_task_status(
                    task_id=task_id,
                    status=TASK_STATUS['COMPLETED'],
                    progress=100
                )
                
                results[task_id] = True
            except Exception as e:
                results[task_id] = str(e)
        
        # 启动并发任务
        threads = []
        for task_id in task_ids:
            thread = threading.Thread(target=process_task, args=(task_id,))
            threads.append(thread)
            thread.start()
        
        # 等待所有任务完成
        for thread in threads:
            thread.join()
        
        # 验证结果
        self.assertEqual(len(results), 3)
        for task_id, result in results.items():
            self.assertTrue(result, f"任务 {task_id} 处理失败: {result}")

    def test_cache_mechanism(self):
        """测试Redis任务缓存"""
        task_id = str(uuid.uuid4())

        # 创建任务
        task_data = self.task_manager.create_task(
            task_id=task_id,
            filename="cache_test.txt",
            work_mode="rule",
            enable_cleaning=False
        )

        # 设置进度到Redis
        self.redis_service.set_task_progress(task_id, 75)

        # 从Redis获取进度
        progress = self.redis_service.get_task_progress(task_id)
        self.assertEqual(progress, 75)

        # 完成任务并缓存
        completed_task = {
            "id": task_id,
            "status": TASK_STATUS['COMPLETED'],
            "result_path": "/test/result.zip"
        }
        self.redis_service.cache_completed_task(task_id, completed_task)

        # 从缓存获取完成的任务
        cached_task = self.redis_service.get_completed_task(task_id)
        self.assertIsNotNone(cached_task)
        self.assertEqual(cached_task["id"], task_id)
        self.assertEqual(cached_task["status"], TASK_STATUS['COMPLETED'])

    def test_file_storage_operations(self):
        """测试文件存储操作"""
        task_id = str(uuid.uuid4())

        # 创建测试结果目录和文件
        test_content = b"Integration test file content"
        result_dir = Path(tempfile.mkdtemp())
        test_file = result_dir / "test_result.json"
        test_file.write_bytes(test_content)

        try:
            # 创建结果ZIP文件
            zip_relative_path = self.file_storage.save_result_zip(
                task_id, result_dir, "test_integration.txt"
            )

            # 获取ZIP文件的完整路径
            zip_full_path = Path(self.file_storage.get_result_file_path(zip_relative_path))
            self.assertTrue(zip_full_path.exists())
            self.assertEqual(zip_full_path.suffix, '.zip')

            # 获取文件信息
            file_info = self.file_storage.get_result_file_info(zip_relative_path)
            self.assertIsNotNone(file_info)
            self.assertTrue(file_info["exists"])
            self.assertGreater(file_info["size"], 0)

            # 测试清理临时文件
            self.file_storage.cleanup_temp_files(task_id)

        finally:
            # 清理测试文件
            import shutil
            shutil.rmtree(result_dir, ignore_errors=True)

def main():
    """主函数 - 支持命令行参数"""
    parser = argparse.ArgumentParser(description='系统集成测试')
    parser.add_argument('--verbose', '-v', action='store_true', help='详细输出')
    parser.add_argument('--skip-check', action='store_true', help='跳过前提条件检查')
    
    args = parser.parse_args()
    
    print("🔗 系统集成测试")
    print("=" * 60)
    
    # 检查前提条件
    if not args.skip_check:
        if not check_prerequisites():
            print("\n❌ 前提条件不满足，请检查数据库和Redis服务")
            return False
    
    # 运行测试
    print("\n🧪 开始运行集成测试...")
    
    # 配置unittest
    verbosity = 2 if args.verbose else 1
    
    # 创建测试套件
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromTestCase(TestSystemIntegration)
    
    # 运行测试
    runner = unittest.TextTestRunner(verbosity=verbosity)
    result = runner.run(suite)
    
    # 输出结果
    print("\n" + "=" * 60)
    if result.wasSuccessful():
        print("🎉 所有集成测试通过")
        return True
    else:
        print(f"❌ 集成测试失败: {len(result.failures)} 个失败, {len(result.errors)} 个错误")
        return False

if __name__ == '__main__':
    success = main()
    sys.exit(0 if success else 1)
