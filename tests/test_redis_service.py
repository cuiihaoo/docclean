"""
Redis服务单元测试
"""

import unittest
import uuid
import time
import threading
from unittest.mock import Mock, patch

from app.services.redis_service import RedisService, RedisLock
from app.constants import TASK_STATUS


class TestRedisService(unittest.TestCase):
    """Redis服务测试类"""
    
    def setUp(self):
        """测试前准备"""
        # 使用Mock Redis客户端进行测试
        self.mock_redis = Mock()
        self.redis_service = RedisService.__new__(RedisService)
        self.redis_service.redis_client = self.mock_redis
        
        # 测试数据
        self.test_task_id = str(uuid.uuid4())
        self.test_task_data = {
            'id': self.test_task_id,
            'filename': 'test.pdf',
            'status': TASK_STATUS['COMPLETED'],
            'status_name': 'completed',
            'progress': 100
        }
    
    def test_cache_completed_task(self):
        """测试缓存已完成任务"""
        self.mock_redis.setex.return_value = True
        
        self.redis_service.cache_completed_task(self.test_task_id, self.test_task_data)
        
        # 验证调用
        self.mock_redis.setex.assert_called_once()
        args = self.mock_redis.setex.call_args[0]
        self.assertIn(self.test_task_id, args[0])  # key包含task_id
        self.assertEqual(args[1], 86400)  # TTL为24小时
    
    def test_get_completed_task(self):
        """测试获取已完成任务缓存"""
        import json
        self.mock_redis.get.return_value = json.dumps(self.test_task_data, ensure_ascii=False)
        
        result = self.redis_service.get_completed_task(self.test_task_id)
        
        self.assertIsNotNone(result)
        self.assertEqual(result['id'], self.test_task_id)
        self.assertEqual(result['status'], TASK_STATUS['COMPLETED'])
    
    def test_get_completed_task_not_found(self):
        """测试获取不存在的任务缓存"""
        self.mock_redis.get.return_value = None
        
        result = self.redis_service.get_completed_task(self.test_task_id)
        
        self.assertIsNone(result)
    
    def test_set_task_progress(self):
        """测试设置任务进度缓存"""
        progress_data = {
            'task_id': self.test_task_id,
            'progress': 50,
            'message': '处理中'
        }
        
        self.mock_redis.setex.return_value = True
        
        self.redis_service.set_task_progress(self.test_task_id, progress_data)
        
        self.mock_redis.setex.assert_called_once()
    
    def test_get_task_progress(self):
        """测试获取任务进度缓存"""
        import json
        progress_data = {
            'task_id': self.test_task_id,
            'progress': 50,
            'message': '处理中'
        }
        
        self.mock_redis.get.return_value = json.dumps(progress_data, ensure_ascii=False)
        
        result = self.redis_service.get_task_progress(self.test_task_id)
        
        self.assertIsNotNone(result)
        self.assertEqual(result['progress'], 50)
    
    def test_mark_message_processed(self):
        """测试标记消息已处理"""
        msg_id = str(uuid.uuid4())
        
        self.mock_redis.setnx.return_value = True
        self.mock_redis.expire.return_value = True
        
        result = self.redis_service.mark_message_processed(self.test_task_id, msg_id)
        
        self.assertTrue(result)
        self.mock_redis.setnx.assert_called_once()
        self.mock_redis.expire.assert_called_once()
    
    def test_is_message_processed(self):
        """测试检查消息是否已处理"""
        msg_id = str(uuid.uuid4())
        
        self.mock_redis.exists.return_value = 1
        
        result = self.redis_service.is_message_processed(self.test_task_id, msg_id)
        
        self.assertTrue(result)
        self.mock_redis.exists.assert_called_once()
    
    def test_delete_cache(self):
        """测试删除缓存"""
        pattern = f"*{self.test_task_id}*"
        keys = [f"key1_{self.test_task_id}", f"key2_{self.test_task_id}"]
        
        self.mock_redis.keys.return_value = keys
        self.mock_redis.delete.return_value = len(keys)
        
        self.redis_service.delete_cache(pattern)
        
        self.mock_redis.keys.assert_called_once_with(pattern)
        self.mock_redis.delete.assert_called_once_with(*keys)


class TestRedisLock(unittest.TestCase):
    """Redis分布式锁测试类"""
    
    def setUp(self):
        """测试前准备"""
        self.mock_redis = Mock()
        self.lock_key = "test_lock"
        self.timeout = 10
    
    def test_acquire_lock_success(self):
        """测试成功获取锁"""
        self.mock_redis.set.return_value = True
        
        lock = RedisLock(self.mock_redis, self.lock_key, self.timeout)
        
        # 测试上下文管理器
        with lock:
            self.assertTrue(lock.acquired)
        
        # 验证调用
        self.mock_redis.set.assert_called_once()
        self.mock_redis.eval.assert_called_once()  # 释放锁的Lua脚本
    
    def test_acquire_lock_failure(self):
        """测试获取锁失败"""
        self.mock_redis.set.return_value = False
        
        lock = RedisLock(self.mock_redis, self.lock_key, self.timeout)
        
        with self.assertRaises(Exception):
            with lock:
                pass
    
    def test_release_lock(self):
        """测试释放锁"""
        self.mock_redis.set.return_value = True
        self.mock_redis.eval.return_value = 1  # 成功释放
        
        lock = RedisLock(self.mock_redis, self.lock_key, self.timeout)
        
        with lock:
            pass
        
        # 验证释放锁的Lua脚本被调用
        self.mock_redis.eval.assert_called_once()


class TestRedisServiceIntegration(unittest.TestCase):
    """Redis服务集成测试（需要真实Redis服务）"""
    
    def setUp(self):
        """测试前准备"""
        try:
            self.redis_service = RedisService()
            # 测试连接
            self.redis_service.redis_client.ping()
            self.redis_available = True
        except Exception:
            self.redis_available = False
            self.skipTest("Redis服务不可用，跳过集成测试")
    
    def test_real_redis_operations(self):
        """测试真实Redis操作"""
        if not self.redis_available:
            self.skipTest("Redis服务不可用")
        
        test_task_id = str(uuid.uuid4())
        test_data = {'test': 'data', 'task_id': test_task_id}
        
        # 测试设置和获取
        self.redis_service.set_task_progress(test_task_id, test_data, ttl=60)
        result = self.redis_service.get_task_progress(test_task_id)
        
        self.assertIsNotNone(result)
        self.assertEqual(result['task_id'], test_task_id)
        
        # 清理测试数据
        self.redis_service.delete_cache(f"*{test_task_id}*")


if __name__ == '__main__':
    unittest.main()
