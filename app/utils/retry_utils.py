"""
重试和错误恢复工具
"""

import time
import functools
from typing import Callable, Type, Union, List, Tuple
from app.exceptions.custom_exceptions import (
    DocCleaningException,
    DatabaseException
)

from app.core.logger import logger

def retry_with_backoff(
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
    backoff_factor: float = 2.0,
    exceptions: Union[Type[Exception], Tuple[Type[Exception], ...]] = Exception,
    on_retry: Callable = None
):
    """
    带指数退避的重试装饰器
    
    Args:
        max_retries: 最大重试次数
        base_delay: 基础延迟时间（秒）
        max_delay: 最大延迟时间（秒）
        backoff_factor: 退避因子
        exceptions: 需要重试的异常类型
        on_retry: 重试时的回调函数
    """
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            last_exception = None
            
            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e
                    
                    if attempt == max_retries:
                        logger.error(f"函数 {func.__name__} 重试 {max_retries} 次后仍然失败: {str(e)}")
                        raise e
                    
                    # 计算延迟时间
                    delay = min(base_delay * (backoff_factor ** attempt), max_delay)
                    
                    logger.warning(f"函数 {func.__name__} 第 {attempt + 1} 次尝试失败: {str(e)}, {delay:.2f}秒后重试")
                    
                    # 调用重试回调
                    if on_retry:
                        try:
                            on_retry(attempt + 1, e, delay)
                        except Exception as callback_error:
                            logger.error(f"重试回调函数执行失败: {callback_error}")
                    
                    time.sleep(delay)
            
            # 这行代码理论上不会执行到，但为了类型检查
            raise last_exception
        
        return wrapper
    return decorator

def circuit_breaker(
    failure_threshold: int = 5,
    recovery_timeout: float = 60.0,
    expected_exception: Type[Exception] = Exception
):
    """
    断路器装饰器
    
    Args:
        failure_threshold: 失败阈值
        recovery_timeout: 恢复超时时间（秒）
        expected_exception: 预期的异常类型
    """
    def decorator(func):
        # 断路器状态
        func._circuit_breaker_state = {
            'failure_count': 0,
            'last_failure_time': None,
            'state': 'CLOSED'  # CLOSED, OPEN, HALF_OPEN
        }
        
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            state = func._circuit_breaker_state
            current_time = time.time()
            
            # 检查断路器状态
            if state['state'] == 'OPEN':
                if current_time - state['last_failure_time'] > recovery_timeout:
                    state['state'] = 'HALF_OPEN'
                    logger.info(f"断路器 {func.__name__} 进入半开状态")
                else:
                    raise DocCleaningException(
                        f"断路器开启，服务 {func.__name__} 暂时不可用",
                        error_code="CIRCUIT_BREAKER_OPEN"
                    )
            
            try:
                result = func(*args, **kwargs)
                
                # 成功时重置计数器
                if state['failure_count'] > 0:
                    logger.info(f"断路器 {func.__name__} 恢复正常，重置失败计数")
                    state['failure_count'] = 0
                    state['state'] = 'CLOSED'
                
                return result
                
            except expected_exception as e:
                state['failure_count'] += 1
                state['last_failure_time'] = current_time
                
                logger.warning(f"断路器 {func.__name__} 记录失败 ({state['failure_count']}/{failure_threshold}): {str(e)}")
                
                if state['failure_count'] >= failure_threshold:
                    state['state'] = 'OPEN'
                    logger.error(f"断路器 {func.__name__} 开启，服务暂时不可用")
                
                raise e
        
        return wrapper
    return decorator

def timeout_handler(timeout_seconds: float):
    """
    超时处理装饰器
    
    Args:
        timeout_seconds: 超时时间（秒）
    """
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            import signal
            
            def timeout_signal_handler(signum, frame):
                raise TimeoutError(f"函数 {func.__name__} 执行超时 ({timeout_seconds}秒)")
            
            # 设置超时信号
            old_handler = signal.signal(signal.SIGALRM, timeout_signal_handler)
            signal.alarm(int(timeout_seconds))
            
            try:
                result = func(*args, **kwargs)
                return result
            except TimeoutError as e:
                logger.error(f"函数执行超时: {str(e)}")
                raise DocCleaningException(
                    f"操作超时: {str(e)}",
                    error_code="OPERATION_TIMEOUT"
                )
            finally:
                # 恢复原来的信号处理器
                signal.alarm(0)
                signal.signal(signal.SIGALRM, old_handler)
        
        return wrapper
    return decorator

def safe_execute(
    func: Callable,
    default_value=None,
    log_errors: bool = True,
    raise_on_error: bool = False
):
    """
    安全执行函数，捕获所有异常
    
    Args:
        func: 要执行的函数
        default_value: 出错时的默认返回值
        log_errors: 是否记录错误日志
        raise_on_error: 是否在出错时抛出异常
    """
    try:
        return func()
    except Exception as e:
        if log_errors:
            logger.error(f"安全执行失败: {str(e)}", exc_info=True)
        
        if raise_on_error:
            raise e
        
        return default_value

def graceful_shutdown(cleanup_functions: List[Callable]):
    """
    优雅关闭处理
    
    Args:
        cleanup_functions: 清理函数列表
    """
    import signal
    import sys
    
    def signal_handler(signum, frame):
        logger.info(f"接收到信号 {signum}，开始优雅关闭...")
        
        for cleanup_func in cleanup_functions:
            try:
                logger.info(f"执行清理函数: {cleanup_func.__name__}")
                cleanup_func()
            except Exception as e:
                logger.error(f"清理函数 {cleanup_func.__name__} 执行失败: {str(e)}")
        
        logger.info("优雅关闭完成")
        sys.exit(0)
    
    # 注册信号处理器
    signal.signal(signal.SIGTERM, signal_handler)
    signal.signal(signal.SIGINT, signal_handler)

class ErrorRecoveryManager:
    """错误恢复管理器"""
    
    def __init__(self):
        self.recovery_strategies = {}
    
    def register_recovery_strategy(self, exception_type: Type[Exception], strategy: Callable):
        """注册恢复策略"""
        self.recovery_strategies[exception_type] = strategy
        logger.info(f"注册恢复策略: {exception_type.__name__} -> {strategy.__name__}")
    
    def recover_from_error(self, exception: Exception, context: dict = None):
        """从错误中恢复"""
        exception_type = type(exception)
        
        # 查找匹配的恢复策略
        for exc_type, strategy in self.recovery_strategies.items():
            if issubclass(exception_type, exc_type):
                try:
                    logger.info(f"尝试使用策略 {strategy.__name__} 恢复错误: {str(exception)}")
                    return strategy(exception, context or {})
                except Exception as recovery_error:
                    logger.error(f"恢复策略执行失败: {str(recovery_error)}")
        
        logger.warning(f"未找到适用的恢复策略: {exception_type.__name__}")
        return False

# 全局错误恢复管理器实例
error_recovery_manager = ErrorRecoveryManager()

# 预定义的恢复策略
def database_recovery_strategy(exception: DatabaseException, context: dict):
    """数据库错误恢复策略"""
    logger.info("执行数据库连接恢复策略")
    # 这里可以实现数据库重连逻辑
    return True

# 注册默认恢复策略
error_recovery_manager.register_recovery_strategy(DatabaseException, database_recovery_strategy)
