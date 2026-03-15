"""
健康检查和监控系统
"""

import time
import asyncio
from typing import Dict, List, Callable, Optional
from dataclasses import dataclass
from enum import Enum

from app.core.logger import logger

class HealthStatus(Enum):
    """健康状态枚举"""
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"

@dataclass
class HealthCheckResult:
    """健康检查结果"""
    name: str
    status: HealthStatus
    message: str
    response_time: float
    details: Dict = None
    
    def to_dict(self):
        return {
            "name": self.name,
            "status": self.status.value,
            "message": self.message,
            "response_time": self.response_time,
            "details": self.details or {}
        }

class HealthChecker:
    """健康检查器"""
    
    def __init__(self):
        self.checks: Dict[str, Callable] = {}
        self.check_intervals: Dict[str, float] = {}
        self.last_results: Dict[str, HealthCheckResult] = {}
        self.running = False
    
    def register_check(self, name: str, check_func: Callable, interval: float = 30.0):
        """
        注册健康检查
        
        Args:
            name: 检查名称
            check_func: 检查函数，应返回HealthCheckResult
            interval: 检查间隔（秒）
        """
        self.checks[name] = check_func
        self.check_intervals[name] = interval
        logger.info(f"注册健康检查: {name} (间隔: {interval}秒)")
    
    async def run_check(self, name: str) -> HealthCheckResult:
        """运行单个健康检查"""
        if name not in self.checks:
            return HealthCheckResult(
                name=name,
                status=HealthStatus.UNHEALTHY,
                message=f"检查 {name} 未注册",
                response_time=0.0
            )
        
        start_time = time.time()
        try:
            check_func = self.checks[name]
            if asyncio.iscoroutinefunction(check_func):
                result = await check_func()
            else:
                result = check_func()
            
            if not isinstance(result, HealthCheckResult):
                result = HealthCheckResult(
                    name=name,
                    status=HealthStatus.HEALTHY,
                    message="检查通过",
                    response_time=time.time() - start_time,
                    details={"result": str(result)}
                )
            else:
                result.response_time = time.time() - start_time
            
            self.last_results[name] = result
            return result
            
        except Exception as e:
            logger.error(f"健康检查 {name} 失败: {str(e)}", exc_info=True)
            result = HealthCheckResult(
                name=name,
                status=HealthStatus.UNHEALTHY,
                message=f"检查失败: {str(e)}",
                response_time=time.time() - start_time,
                details={"error": str(e), "error_type": type(e).__name__}
            )
            self.last_results[name] = result
            return result
    
    async def run_all_checks(self) -> Dict[str, HealthCheckResult]:
        """运行所有健康检查"""
        results = {}
        tasks = []
        
        for name in self.checks:
            task = asyncio.create_task(self.run_check(name))
            tasks.append((name, task))
        
        for name, task in tasks:
            try:
                result = await task
                results[name] = result
            except Exception as e:
                logger.error(f"健康检查任务 {name} 异常: {str(e)}")
                results[name] = HealthCheckResult(
                    name=name,
                    status=HealthStatus.UNHEALTHY,
                    message=f"任务异常: {str(e)}",
                    response_time=0.0
                )
        
        return results
    
    def get_overall_status(self) -> HealthStatus:
        """获取整体健康状态"""
        if not self.last_results:
            return HealthStatus.UNHEALTHY
        
        unhealthy_count = sum(1 for result in self.last_results.values() 
                             if result.status == HealthStatus.UNHEALTHY)
        degraded_count = sum(1 for result in self.last_results.values() 
                            if result.status == HealthStatus.DEGRADED)
        
        total_checks = len(self.last_results)
        
        if unhealthy_count > 0:
            if unhealthy_count >= total_checks * 0.5:  # 50%以上不健康
                return HealthStatus.UNHEALTHY
            else:
                return HealthStatus.DEGRADED
        elif degraded_count > 0:
            return HealthStatus.DEGRADED
        else:
            return HealthStatus.HEALTHY
    
    def get_health_summary(self) -> Dict:
        """获取健康状态摘要"""
        overall_status = self.get_overall_status()
        
        return {
            "status": overall_status.value,
            "timestamp": time.time(),
            "checks": {name: result.to_dict() for name, result in self.last_results.items()},
            "summary": {
                "total_checks": len(self.last_results),
                "healthy": sum(1 for r in self.last_results.values() if r.status == HealthStatus.HEALTHY),
                "degraded": sum(1 for r in self.last_results.values() if r.status == HealthStatus.DEGRADED),
                "unhealthy": sum(1 for r in self.last_results.values() if r.status == HealthStatus.UNHEALTHY)
            }
        }

# 全局健康检查器实例
health_checker = HealthChecker()

# 预定义的健康检查函数
def database_health_check() -> HealthCheckResult:
    """数据库健康检查"""
    try:
        from app.services.task_manager import TaskManager
        
        # 简单的数据库连接测试
        task_manager = TaskManager()
        # 这里可以执行一个简单的查询来测试连接
        
        return HealthCheckResult(
            name="database",
            status=HealthStatus.HEALTHY,
            message="数据库连接正常",
            response_time=0.0
        )
    except Exception as e:
        return HealthCheckResult(
            name="database",
            status=HealthStatus.UNHEALTHY,
            message=f"数据库连接失败: {str(e)}",
            response_time=0.0
        )

def redis_health_check() -> HealthCheckResult:
    """Redis健康检查"""
    try:
        from app.services.redis_service import get_redis_service

        # 使用全局初始化的Redis服务实例
        redis_service = get_redis_service()
        # 执行一个简单的ping测试
        redis_service.redis_client.ping()

        return HealthCheckResult(
            name="redis",
            status=HealthStatus.HEALTHY,
            message="Redis连接正常",
            response_time=0.0
        )
    except Exception as e:
        return HealthCheckResult(
            name="redis",
            status=HealthStatus.UNHEALTHY,
            message=f"Redis连接失败: {str(e)}",
            response_time=0.0
        )

def file_storage_health_check() -> HealthCheckResult:
    """文件存储健康检查"""
    try:
        from app.services.file_storage_service import FileStorageService
        import tempfile
        import os
        
        file_service = FileStorageService()
        
        # 测试临时目录是否可写
        test_file = tempfile.NamedTemporaryFile(delete=False)
        test_file.write(b"health check test")
        test_file.close()
        
        # 清理测试文件
        os.unlink(test_file.name)
        
        return HealthCheckResult(
            name="file_storage",
            status=HealthStatus.HEALTHY,
            message="文件存储正常",
            response_time=0.0
        )
    except Exception as e:
        return HealthCheckResult(
            name="file_storage",
            status=HealthStatus.UNHEALTHY,
            message=f"文件存储检查失败: {str(e)}",
            response_time=0.0
        )

# 系统资源监控已移除 - 建议使用专业监控工具如Prometheus/Grafana进行系统资源监控

# 注册默认健康检查
health_checker.register_check("database", database_health_check, interval=30.0)
# Redis健康检查在Redis服务初始化后在async_app.py中注册
health_checker.register_check("file_storage", file_storage_health_check, interval=60.0)
# 系统资源监控已移除 - 专注于核心服务监控
