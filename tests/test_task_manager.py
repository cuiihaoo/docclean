"""
TaskManager单元测试
"""

import unittest
import uuid
import tempfile
import os
from datetime import datetime
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.services.task_manager import TaskManager
from app.models.base import Base
from app.models.task import CleaningTask
from app.constants import TASK_STATUS


class TestTaskManager(unittest.TestCase):
    """TaskManager测试类"""

    def setUp(self):
        """测试前准备"""
        # 使用MySQL开发数据库（与生产环境驱动一致）
        self.test_db_url = "mysql+pymysql://root:password@localhost:3307/doc_cleaning_dev"

        # 初始化TaskManager
        self.task_manager = TaskManager(self.test_db_url)
        
        # 测试数据
        self.test_task_id = str(uuid.uuid4())
        self.test_filename = "test_document.pdf"
        self.test_file_size = 1024000
        self.test_work_mode = "rule"
        
    def tearDown(self):
        """测试后清理"""
        # 清理测试数据
        session = self.task_manager.get_session()
        try:
            # 删除测试任务相关的所有数据
            from app.models.task import CleaningTask

            session.query(CleaningTask).filter(
                CleaningTask.id == self.test_task_id
            ).delete()
            session.commit()
        except Exception as e:
            session.rollback()
            print(f"清理测试数据失败: {e}")
        finally:
            session.close()

        self.task_manager.close_session()
    
    def test_create_task(self):
        """测试创建任务"""
        task = self.task_manager.create_task(
            task_id=self.test_task_id,
            filename=self.test_filename,
            work_mode=self.test_work_mode,
            enable_cleaning=False
        )
        
        self.assertIsNotNone(task)
        self.assertEqual(task['id'], self.test_task_id)
        self.assertEqual(task['filename'], self.test_filename)

        self.assertEqual(task['work_mode'], self.test_work_mode)
        self.assertEqual(task['status'], TASK_STATUS['PENDING'])
        self.assertEqual(task['status_name'], 'pending')
    
    def test_get_task(self):
        """测试获取任务"""
        # 先创建任务
        self.task_manager.create_task(
            task_id=self.test_task_id,
            filename=self.test_filename,
            work_mode=self.test_work_mode,
            enable_cleaning=False
        )
        
        # 获取任务
        task = self.task_manager.get_task(self.test_task_id)
        
        self.assertIsNotNone(task)
        self.assertEqual(task['id'], self.test_task_id)
        self.assertEqual(task['filename'], self.test_filename)
    
    def test_get_nonexistent_task(self):
        """测试获取不存在的任务"""
        task = self.task_manager.get_task("nonexistent-task-id")
        self.assertIsNone(task)
    
    def test_update_task_status(self):
        """测试更新任务状态"""
        # 先创建任务
        self.task_manager.create_task(
            task_id=self.test_task_id,
            filename=self.test_filename,
            work_mode=self.test_work_mode,
            enable_cleaning=False
        )
        
        # 更新状态
        success = self.task_manager.update_task_status(
            self.test_task_id,
            TASK_STATUS['PROCESSING'],
            message="开始处理",
            progress=10
        )
        
        self.assertTrue(success)
        
        # 验证更新结果
        task = self.task_manager.get_task(self.test_task_id)
        self.assertEqual(task['status'], TASK_STATUS['PROCESSING'])
        self.assertEqual(task['progress'], 10)
    
    def test_update_nonexistent_task(self):
        """测试更新不存在的任务"""
        success = self.task_manager.update_task_status(
            "nonexistent-task-id",
            TASK_STATUS['PROCESSING']
        )
        self.assertFalse(success)
    

    
    def test_list_tasks(self):
        """测试列出任务"""
        # 创建多个任务
        for i in range(3):
            task_id = str(uuid.uuid4())
            self.task_manager.create_task(
                task_id=task_id,
                filename=f"test_{i}.pdf",
                work_mode="rule",
                enable_cleaning=False
            )
        
        # 列出所有任务
        tasks = self.task_manager.list_tasks()
        self.assertGreaterEqual(len(tasks), 3)
        
        # 按状态过滤
        pending_tasks = self.task_manager.list_tasks(status=TASK_STATUS['PENDING'])
        self.assertGreaterEqual(len(pending_tasks), 3)
        
        # 测试分页
        limited_tasks = self.task_manager.list_tasks(limit=2)
        self.assertEqual(len(limited_tasks), 2)
    
    def test_cleanup_expired_tasks(self):
        """测试清理过期任务"""
        from datetime import datetime, timedelta
        from app.models.task import CleaningTask

        # 创建任务
        self.task_manager.create_task(
            task_id=self.test_task_id,
            filename=self.test_filename,
            work_mode=self.test_work_mode,
            enable_cleaning=False
        )

        # 手动修改任务的过期时间为过去的时间
        session = self.task_manager.get_session()
        try:
            task = session.query(CleaningTask).filter(CleaningTask.id == self.test_task_id).first()
            if task:
                task.expires_at = datetime.utcnow() - timedelta(hours=1)  # 设置为1小时前过期
                session.commit()
        finally:
            session.close()

        # 清理过期任务
        deleted_count = self.task_manager.cleanup_expired_tasks(days=0)

        # 验证任务被删除
        task = self.task_manager.get_task(self.test_task_id)
        self.assertIsNone(task)
        self.assertEqual(deleted_count, 1)
    
    def test_invalid_work_mode(self):
        """测试无效的工作模式"""
        with self.assertRaises(ValueError):
            self.task_manager.create_task(
                task_id=self.test_task_id,
                filename=self.test_filename,
                work_mode="invalid_mode",
                enable_cleaning=False
            )


if __name__ == '__main__':
    unittest.main()
