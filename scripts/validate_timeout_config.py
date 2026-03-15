#!/usr/bin/env python3
"""
超时配置验证脚本
验证新的超时配置体系是否合理
"""

import sys
import os

# 添加项目根目录到Python路径
sys.path.insert(0, '/data/doc_cleaning')

# 直接导入配置类，避免导入整个应用
from app.config import Settings


def validate_timeout_configuration():
    """验证超时配置的合理性"""
    print("=" * 60)
    print("超时配置验证")
    print("=" * 60)
    
    # 测试不同的任务超时值
    test_cases = [300, 600, 900, 1200, 1800, 3600]
    
    print("\n📊 基于不同任务超时的配置计算结果:")
    print("-" * 60)
    print(f"{'任务超时':<10} {'锁超时':<10} {'PDF超时':<10} {'VLM超时':<10} {'缓存TTL':<12}")
    print("-" * 60)
    
    for task_timeout in test_cases:
        try:
            timeouts = Settings.calculate_timeouts(task_timeout)
            print(f"{timeouts['task_timeout']:<10} "
                  f"{timeouts['consumer_lock_timeout']:<10} "
                  f"{timeouts['pdf_pool_timeout']:<10} "
                  f"{timeouts['vlm_request_timeout']:<10} "
                  f"{timeouts['task_cache_ttl']:<12}")
        except ValueError as e:
            print(f"{task_timeout:<10} ERROR: {e}")
    
    # 验证层级关系
    print("\n🔍 验证超时层级关系:")
    print("-" * 60)
    
    for task_timeout in [900, 1800]:  # 测试典型值
        timeouts = Settings.calculate_timeouts(task_timeout)
        
        print(f"\n任务超时: {task_timeout}秒")
        
        # 检查锁超时 > 任务超时
        lock_ok = timeouts['consumer_lock_timeout'] > timeouts['task_timeout']
        print(f"  ✅ 锁超时 > 任务超时: {lock_ok} "
              f"({timeouts['consumer_lock_timeout']} > {timeouts['task_timeout']})")
        
        # 检查任务超时 > PDF超时
        pdf_ok = timeouts['task_timeout'] > timeouts['pdf_pool_timeout']
        print(f"  ✅ 任务超时 > PDF超时: {pdf_ok} "
              f"({timeouts['task_timeout']} > {timeouts['pdf_pool_timeout']})")
        
        # 检查缓存TTL > 任务超时
        cache_ok = timeouts['task_cache_ttl'] > timeouts['task_timeout']
        print(f"  ✅ 缓存TTL > 任务超时: {cache_ok} "
              f"({timeouts['task_cache_ttl']} > {timeouts['task_timeout']})")
        
        # 检查VLM超时合理性
        vlm_ok = 60 <= timeouts['vlm_request_timeout'] <= 300
        print(f"  ✅ VLM超时合理: {vlm_ok} "
              f"({timeouts['vlm_request_timeout']}秒 在 60-300秒范围内)")
    
    # 检查当前配置
    print("\n⚙️  当前系统配置:")
    print("-" * 60)
    
    try:
        from app.config import settings
        current_timeouts = settings.default_timeouts
        
        print(f"默认任务超时: {settings.default_task_timeout}秒")
        print(f"VLM请求超时: {settings.vlm_request_timeout}秒")
        print(f"OSS预签名URL过期: {settings.oss_presigned_url_expires}秒")
        print(f"Redis连接超时: {settings.redis_socket_timeout}秒")
        
        print(f"\n基于默认任务超时的计算结果:")
        for key, value in current_timeouts.items():
            print(f"  {key}: {value}秒")
            
    except Exception as e:
        print(f"❌ 获取当前配置失败: {e}")
    
    # 性能估算
    print("\n⏱️  性能估算:")
    print("-" * 60)
    
    scenarios = [
        ("小文档 (无图片)", 0),
        ("中文档 (5张图片)", 5),
        ("大文档 (20张图片)", 20),
        ("超大文档 (50张图片)", 50)
    ]
    
    vlm_timeout = 120  # VLM单请求超时
    vlm_workers = 10   # VLM并发数
    base_processing = 60  # 基础处理时间（LibreOffice + PyMuPDF）
    
    for desc, image_count in scenarios:
        if image_count == 0:
            estimated_time = base_processing
        else:
            vlm_time = (image_count / vlm_workers) * vlm_timeout
            estimated_time = base_processing + vlm_time
        
        # 建议的任务超时
        recommended_timeout = max(estimated_time * 1.5, 300)  # 1.5倍缓冲，最少5分钟
        
        print(f"{desc}:")
        print(f"  预估处理时间: {estimated_time:.0f}秒")
        print(f"  建议任务超时: {recommended_timeout:.0f}秒")
        print()
    
    print("🎯 配置建议:")
    print("-" * 60)
    print("1. 对于大多数文档，DEFAULT_TASK_TIMEOUT=900秒(15分钟)是合理的")
    print("2. VLM_REQUEST_TIMEOUT=120秒对单个请求足够")
    print("3. 用户可以根据文档复杂度调整timeout_seconds参数")
    print("4. 系统会自动计算其他相关超时，确保层级关系正确")
    print("\n✅ 超时配置验证完成!")


if __name__ == "__main__":
    validate_timeout_configuration()