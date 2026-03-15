#!/usr/bin/env python3
"""
独立的超时配置计算器
不依赖应用程序模块，可以独立运行
"""

def calculate_timeouts(task_timeout: int) -> dict:
    """
    基于任务超时计算其他相关超时值
    
    Args:
        task_timeout: 任务级超时时间（秒）
    
    Returns:
        dict: 包含各种超时配置的字典
    """
    if task_timeout < 300:
        raise ValueError("任务超时不能少于5分钟(300秒)")
    
    return {
        'task_timeout': task_timeout,
        'consumer_lock_timeout': task_timeout + 60,                    # 锁超时比任务超时多1分钟
        'pdf_pool_timeout': max(task_timeout - 120, 180),              # PDF处理比任务超时少2分钟，最少3分钟
        'vlm_request_timeout': 120,                                     # VLM单请求固定120秒
        'task_cache_ttl': max(task_timeout * 2, 86400)                 # 缓存至少是任务超时的2倍，最少24小时
    }


def main():
    """主函数"""
    print("=" * 70)
    print("超时配置计算器")
    print("=" * 70)
    
    # 测试不同的任务超时值
    test_cases = [300, 600, 900, 1200, 1800, 3600]
    
    print("\n📊 基于不同任务超时的配置计算结果:")
    print("-" * 70)
    print(f"{'任务超时':<10} {'锁超时':<10} {'PDF超时':<10} {'VLM超时':<10} {'缓存TTL':<12}")
    print("-" * 70)
    
    for task_timeout in test_cases:
        try:
            timeouts = calculate_timeouts(task_timeout)
            print(f"{timeouts['task_timeout']:<10} "
                  f"{timeouts['consumer_lock_timeout']:<10} "
                  f"{timeouts['pdf_pool_timeout']:<10} "
                  f"{timeouts['vlm_request_timeout']:<10} "
                  f"{timeouts['task_cache_ttl']:<12}")
        except ValueError as e:
            print(f"{task_timeout:<10} ERROR: {e}")
    
    # 验证层级关系
    print("\n🔍 验证超时层级关系:")
    print("-" * 70)
    
    for task_timeout in [900, 1800]:  # 测试典型值
        timeouts = calculate_timeouts(task_timeout)
        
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
    
    # 性能估算
    print("\n⏱️  性能估算:")
    print("-" * 70)
    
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
    
    print("🎯 新配置的优势:")
    print("-" * 70)
    print("1. ✅ 统一管理: 只需配置 DEFAULT_TASK_TIMEOUT")
    print("2. ✅ 层级清晰: 锁超时 > 任务超时 > PDF超时")
    print("3. ✅ 自动适配: 其他超时基于任务超时动态计算")
    print("4. ✅ VLM优化: 单请求超时从300秒优化为120秒")
    print("5. ✅ 配置简化: 移除了3个冗余的超时环境变量")
    
    print("\n✅ 超时配置验证完成!")


if __name__ == "__main__":
    main()