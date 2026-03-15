#!/usr/bin/env python3
"""
快速测试脚本 - 只测试不依赖外部服务的功能
"""

import sys
import os
import logging
from pathlib import Path

# 添加项目根目录到Python路径
project_root = Path(__file__).parent.parent
sys.path.append(str(project_root))

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def test_imports():
    """测试模块导入"""
    logger.info("🧪 测试模块导入...")
    
    try:
        from app.exceptions.custom_exceptions import (
            DocCleaningException,
            FileValidationException,
            TaskNotFoundException
        )
        from app.utils.retry_utils import retry_with_backoff, safe_execute
        from app.constants import TASK_STATUS
        
        logger.info("✅ 模块导入测试通过")
        return True
    except ImportError as e:
        logger.error(f"❌ 模块导入失败: {e}")
        return False

def test_custom_exceptions():
    """测试自定义异常"""
    logger.info("🧪 测试自定义异常...")
    
    try:
        from app.exceptions.custom_exceptions import (
            FileValidationException,
            TaskNotFoundException
        )
        
        # 测试文件验证异常
        exc1 = FileValidationException("文件无效", filename="test.txt")
        assert exc1.error_code == "FILE_VALIDATION_ERROR"
        assert exc1.details["filename"] == "test.txt"
        
        # 测试任务未找到异常
        exc2 = TaskNotFoundException("task-123")
        assert exc2.error_code == "TASK_NOT_FOUND"
        assert exc2.details["task_id"] == "task-123"
        
        logger.info("✅ 自定义异常测试通过")
        return True
    except Exception as e:
        logger.error(f"❌ 自定义异常测试失败: {e}")
        return False

def test_retry_utils():
    """测试重试工具"""
    logger.info("🧪 测试重试工具...")
    
    try:
        from app.utils.retry_utils import safe_execute
        
        # 测试正常执行
        result1 = safe_execute(lambda: "正常结果")
        assert result1 == "正常结果"
        
        # 测试异常处理
        result2 = safe_execute(
            lambda: 1/0,
            default_value="默认值",
            log_errors=False
        )
        assert result2 == "默认值"
        
        logger.info("✅ 重试工具测试通过")
        return True
    except Exception as e:
        logger.error(f"❌ 重试工具测试失败: {e}")
        return False

def test_constants():
    """测试常量定义"""
    logger.info("🧪 测试常量定义...")
    
    try:
        from app.constants import TASK_STATUS, WORK_MODE_MAPPING

        # 验证任务状态常量
        assert 'PENDING' in TASK_STATUS
        assert 'PROCESSING' in TASK_STATUS
        assert 'COMPLETED' in TASK_STATUS
        assert 'FAILED' in TASK_STATUS

        # 验证工作模式常量
        assert 'rule' in WORK_MODE_MAPPING
        assert 'ocr' in WORK_MODE_MAPPING
        
        logger.info("✅ 常量定义测试通过")
        return True
    except Exception as e:
        logger.error(f"❌ 常量定义测试失败: {e}")
        return False

def test_file_storage_basic():
    """测试文件存储基础功能（不需要外部服务）"""
    logger.info("🧪 测试文件存储基础功能...")
    
    try:
        from app.services.file_storage_service import FileStorageService
        import tempfile
        
        # 创建临时目录进行测试
        with tempfile.TemporaryDirectory() as temp_dir:
            # 初始化统一临时路径服务
            from app.services.temp_path_service import init_temp_path_service
            init_temp_path_service(temp_dir)
            
            file_service = FileStorageService()
            
            # 测试文件验证
            class MockFile:
                def __init__(self, filename, size=1024):
                    self.filename = filename
                    self.size = size
            
            # 测试有效文件
            valid_file = MockFile("test.pdf")
            is_valid, message = file_service.validate_file(valid_file)
            assert is_valid == True
            
            # 测试无效文件
            invalid_file = MockFile("test.xyz")
            is_valid, message = file_service.validate_file(invalid_file)
            assert is_valid == False
            
            logger.info("✅ 文件存储基础功能测试通过")
            return True
    except Exception as e:
        logger.error(f"❌ 文件存储基础功能测试失败: {e}")
        return False

def test_health_checker_basic():
    """测试健康检查器基础功能"""
    logger.info("🧪 测试健康检查器基础功能...")
    
    try:
        from app.health.health_checker import HealthChecker, HealthStatus, HealthCheckResult
        
        # 创建健康检查器
        checker = HealthChecker()
        
        # 注册一个简单的检查
        def simple_check():
            return HealthCheckResult(
                name="simple",
                status=HealthStatus.HEALTHY,
                message="测试通过",
                response_time=0.1
            )
        
        checker.register_check("simple", simple_check)
        
        # 验证检查已注册
        assert "simple" in checker.checks
        
        logger.info("✅ 健康检查器基础功能测试通过")
        return True
    except Exception as e:
        logger.error(f"❌ 健康检查器基础功能测试失败: {e}")
        return False

def test_storage_service_factory():
    """测试存储服务工厂"""
    logger.info("🧪 测试存储服务工厂...")

    try:
        from app.config import Settings
        from app.services.file_storage_service import create_storage_service, FileStorageService
        from app.services.temp_path_service import init_temp_path_service
        import tempfile
        
        # 初始化统一临时路径服务
        with tempfile.TemporaryDirectory() as temp_dir:
            init_temp_path_service(temp_dir)
            
            # 测试NAS存储服务创建
            nas_config = Settings(storage_type="nas")
            nas_service = create_storage_service(nas_config)
            assert isinstance(nas_service, FileStorageService)

            # 测试默认存储服务创建
            default_config = Settings(storage_type="unknown")
            default_service = create_storage_service(default_config)
            assert isinstance(default_service, FileStorageService)

        logger.info("✅ 存储服务工厂测试通过")
        return True
    except Exception as e:
        logger.error(f"❌ 存储服务工厂测试失败: {e}")
        return False

def main():
    """主函数"""
    logger.info("🚀 开始快速测试（无外部依赖）")
    logger.info("=" * 60)
    
    tests = [
        ("模块导入", test_imports),
        ("自定义异常", test_custom_exceptions),
        ("重试工具", test_retry_utils),
        ("常量定义", test_constants),
        ("文件存储基础功能", test_file_storage_basic),
        ("健康检查器基础功能", test_health_checker_basic),
        ("存储服务工厂", test_storage_service_factory)
    ]
    
    passed = 0
    total = len(tests)
    
    for test_name, test_func in tests:
        logger.info(f"\n🧪 执行测试: {test_name}")
        try:
            if test_func():
                passed += 1
            else:
                logger.error(f"❌ 测试失败: {test_name}")
        except Exception as e:
            logger.error(f"❌ 测试异常: {test_name} - {e}")
    
    # 输出测试结果
    logger.info("\n" + "=" * 60)
    logger.info("📊 快速测试结果:")
    
    success_rate = (passed / total * 100) if total > 0 else 0
    logger.info(f"🎯 成功率: {success_rate:.1f}% ({passed}/{total})")
    
    if success_rate >= 80:
        logger.info("🎉 快速测试通过!")
        return True
    else:
        logger.error("⚠️  快速测试失败")
        return False

if __name__ == "__main__":
    success = main()
    if not success:
        sys.exit(1)
