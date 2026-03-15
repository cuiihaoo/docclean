"""
重试工具函数单元测试
测试app/utils/retry_utils.py中的工具函数
"""

import unittest
import time
import signal
from unittest.mock import Mock, patch, MagicMock

from app.utils.retry_utils import (
    retry_with_backoff,
    circuit_breaker,
    timeout_handler,
    safe_execute,
    ErrorRecoveryManager,
    error_recovery_manager
)
from app.exceptions.custom_exceptions import DocCleaningException, DatabaseException


class TestRetryUtils(unittest.TestCase):
    """重试工具函数测试类"""

    def test_retry_with_backoff_success(self):
        """测试重试装饰器 - 成功情况"""
        call_count = 0
        
        @retry_with_backoff(max_retries=3, base_delay=0.1)
        def test_func():
            nonlocal call_count
            call_count += 1
            return "success"
        
        result = test_func()
        self.assertEqual(result, "success")
        self.assertEqual(call_count, 1)

    def test_retry_with_backoff_eventual_success(self):
        """测试重试装饰器 - 最终成功"""
        call_count = 0
        
        @retry_with_backoff(max_retries=3, base_delay=0.1)
        def test_func():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ValueError("临时失败")
            return "success"
        
        result = test_func()
        self.assertEqual(result, "success")
        self.assertEqual(call_count, 3)

    def test_retry_with_backoff_max_retries_exceeded(self):
        """测试重试装饰器 - 超过最大重试次数"""
        call_count = 0
        
        @retry_with_backoff(max_retries=2, base_delay=0.1)
        def test_func():
            nonlocal call_count
            call_count += 1
            raise ValueError("持续失败")
        
        with self.assertRaises(ValueError):
            test_func()
        
        self.assertEqual(call_count, 3)  # 初始调用 + 2次重试

    def test_retry_with_backoff_specific_exceptions(self):
        """测试重试装饰器 - 特定异常类型"""
        @retry_with_backoff(max_retries=2, base_delay=0.1, exceptions=ValueError)
        def test_func(should_raise_value_error=True):
            if should_raise_value_error:
                raise ValueError("值错误")
            else:
                raise TypeError("类型错误")
        
        # ValueError应该被重试
        with self.assertRaises(ValueError):
            test_func(True)
        
        # TypeError不应该被重试，直接抛出
        with self.assertRaises(TypeError):
            test_func(False)

    def test_retry_with_backoff_callback(self):
        """测试重试装饰器 - 回调函数"""
        callback_calls = []
        
        def on_retry_callback(attempt, exception, delay):
            callback_calls.append((attempt, str(exception), delay))
        
        @retry_with_backoff(max_retries=2, base_delay=0.1, on_retry=on_retry_callback)
        def test_func():
            raise ValueError("测试异常")
        
        with self.assertRaises(ValueError):
            test_func()
        
        self.assertEqual(len(callback_calls), 2)
        self.assertEqual(callback_calls[0][0], 1)  # 第一次重试
        self.assertEqual(callback_calls[1][0], 2)  # 第二次重试

    def test_circuit_breaker_normal_operation(self):
        """测试断路器 - 正常操作"""
        @circuit_breaker(failure_threshold=3, recovery_timeout=1.0)
        def test_func():
            return "success"
        
        result = test_func()
        self.assertEqual(result, "success")
        self.assertEqual(test_func._circuit_breaker_state['state'], 'CLOSED')

    def test_circuit_breaker_failure_threshold(self):
        """测试断路器 - 失败阈值"""
        @circuit_breaker(failure_threshold=2, recovery_timeout=1.0)
        def test_func():
            raise ValueError("测试失败")
        
        # 前两次失败不会触发断路器
        with self.assertRaises(ValueError):
            test_func()
        with self.assertRaises(ValueError):
            test_func()
        
        # 第三次失败应该触发断路器开启
        self.assertEqual(test_func._circuit_breaker_state['state'], 'OPEN')
        
        # 断路器开启后应该抛出DocCleaningException
        with self.assertRaises(DocCleaningException):
            test_func()

    def test_circuit_breaker_recovery(self):
        """测试断路器 - 恢复机制"""
        @circuit_breaker(failure_threshold=1, recovery_timeout=0.1)
        def test_func(should_fail=True):
            if should_fail:
                raise ValueError("测试失败")
            return "success"
        
        # 触发断路器开启
        with self.assertRaises(ValueError):
            test_func(True)
        self.assertEqual(test_func._circuit_breaker_state['state'], 'OPEN')
        
        # 等待恢复超时
        time.sleep(0.2)
        
        # 成功调用应该恢复断路器
        result = test_func(False)
        self.assertEqual(result, "success")
        self.assertEqual(test_func._circuit_breaker_state['state'], 'CLOSED')

    @patch('signal.signal')
    @patch('signal.alarm')
    def test_timeout_handler_success(self, mock_alarm, mock_signal):
        """测试超时处理装饰器 - 成功情况"""
        @timeout_handler(timeout_seconds=5.0)
        def test_func():
            return "success"
        
        result = test_func()
        self.assertEqual(result, "success")
        
        # 验证信号设置和清理
        mock_signal.assert_called()
        mock_alarm.assert_called()

    def test_safe_execute_success(self):
        """测试安全执行 - 成功情况"""
        def test_func():
            return "success"
        
        result = safe_execute(test_func)
        self.assertEqual(result, "success")

    def test_safe_execute_with_exception(self):
        """测试安全执行 - 异常情况"""
        def test_func():
            raise ValueError("测试异常")
        
        # 不抛出异常，返回默认值
        result = safe_execute(test_func, default_value="default", raise_on_error=False)
        self.assertEqual(result, "default")
        
        # 抛出异常
        with self.assertRaises(ValueError):
            safe_execute(test_func, raise_on_error=True)

    def test_error_recovery_manager(self):
        """测试错误恢复管理器"""
        manager = ErrorRecoveryManager()
        
        # 注册恢复策略
        def test_strategy(exception, context):
            return f"recovered from {type(exception).__name__}"
        
        manager.register_recovery_strategy(ValueError, test_strategy)
        
        # 测试恢复
        test_exception = ValueError("测试异常")
        result = manager.recover_from_error(test_exception)
        self.assertEqual(result, "recovered from ValueError")
        
        # 测试未注册的异常类型
        test_exception2 = TypeError("类型错误")
        result2 = manager.recover_from_error(test_exception2)
        self.assertFalse(result2)

    def test_error_recovery_manager_inheritance(self):
        """测试错误恢复管理器 - 继承关系"""
        manager = ErrorRecoveryManager()
        
        # 为基类注册策略
        def base_strategy(exception, context):
            return "base recovery"
        
        manager.register_recovery_strategy(Exception, base_strategy)
        
        # 子类异常应该也能使用基类策略
        test_exception = ValueError("值错误")
        result = manager.recover_from_error(test_exception)
        self.assertEqual(result, "base recovery")

    def test_global_error_recovery_manager(self):
        """测试全局错误恢复管理器"""
        # 测试预注册的数据库恢复策略
        db_exception = DatabaseException("数据库连接失败")
        result = error_recovery_manager.recover_from_error(db_exception)
        self.assertTrue(result)

    def test_delay_calculation(self):
        """测试延迟时间计算"""
        @retry_with_backoff(max_retries=3, base_delay=1.0, max_delay=10.0, backoff_factor=2.0)
        def test_func():
            raise ValueError("测试")
        
        with patch('time.sleep') as mock_sleep:
            with self.assertRaises(ValueError):
                test_func()
            
            # 验证延迟时间计算
            calls = mock_sleep.call_args_list
            self.assertEqual(len(calls), 3)  # 3次重试
            
            # 第一次重试: 1.0 * 2^0 = 1.0
            self.assertEqual(calls[0][0][0], 1.0)
            # 第二次重试: 1.0 * 2^1 = 2.0
            self.assertEqual(calls[1][0][0], 2.0)
            # 第三次重试: 1.0 * 2^2 = 4.0
            self.assertEqual(calls[2][0][0], 4.0)

    def test_max_delay_limit(self):
        """测试最大延迟时间限制"""
        @retry_with_backoff(max_retries=5, base_delay=1.0, max_delay=3.0, backoff_factor=2.0)
        def test_func():
            raise ValueError("测试")
        
        with patch('time.sleep') as mock_sleep:
            with self.assertRaises(ValueError):
                test_func()
            
            calls = mock_sleep.call_args_list
            # 验证延迟时间不超过max_delay
            for call in calls:
                self.assertLessEqual(call[0][0], 3.0)


if __name__ == '__main__':
    unittest.main()
