#!/usr/bin/env python3
"""
运行所有类型测试的统一脚本
"""

import sys
import os
import subprocess
import argparse
from pathlib import Path

# 添加项目根目录到Python路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

def run_script(script_path, args=None):
    """运行指定的测试脚本"""
    cmd = [sys.executable, str(script_path)]
    if args:
        cmd.extend(args)
    
    try:
        result = subprocess.run(cmd, cwd=project_root, check=True)
        return True
    except subprocess.CalledProcessError as e:
        print(f"脚本执行失败: {script_path} (退出码: {e.returncode})")
        return False

def main():
    parser = argparse.ArgumentParser(description="运行所有类型的测试")
    parser.add_argument("--verbose", "-v", action="store_true", help="详细输出")
    parser.add_argument("--skip-unit", action="store_true", help="跳过单元测试")
    parser.add_argument("--skip-integration", action="store_true", help="跳过集成测试")
    parser.add_argument("--skip-api", action="store_true", help="跳过API测试")
    parser.add_argument("--skip-performance", action="store_true", help="跳过性能测试")
    parser.add_argument("--only", choices=["unit", "integration", "api", "performance"], 
                       help="只运行指定类型的测试")
    
    args = parser.parse_args()
    
    print("🚀 运行所有类型测试")
    print("=" * 60)
    
    success_count = 0
    total_count = 0
    
    # 准备参数
    script_args = []
    if args.verbose:
        script_args.append("--verbose")
    
    # 定义测试脚本
    test_scripts = [
        ("unit", "单元测试", project_root / "scripts" / "run_tests.py"),
        ("integration", "集成测试", project_root / "test_docs" / "integration_tests" / "run_integration_tests.py"),
        ("api", "API测试", project_root / "test_docs" / "api_tests" / "run_api_tests.py"),
        ("performance", "性能测试", project_root / "test_docs" / "performance_tests" / "run_performance_tests.py")
    ]
    
    # 根据参数决定运行哪些测试
    for test_type, description, script_path in test_scripts:
        # 检查是否只运行特定测试
        if args.only and args.only != test_type:
            continue
            
        # 检查是否跳过此测试
        skip_attr = f"skip_{test_type}"
        if hasattr(args, skip_attr) and getattr(args, skip_attr):
            print(f"⏭️  跳过 {description}")
            continue
        
        # 检查脚本是否存在
        if not script_path.exists():
            print(f"⚠️  跳过 {description}: 脚本不存在 ({script_path})")
            continue
        
        print(f"\n{'='*20} {description} {'='*20}")
        total_count += 1
        
        if run_script(script_path, script_args):
            success_count += 1
            print(f"✅ {description} - 成功")
        else:
            print(f"❌ {description} - 失败")
    
    # 输出总结
    print(f"\n{'='*60}")
    print(f"📊 测试总结")
    print(f"{'='*60}")
    print(f"成功: {success_count}/{total_count}")
    
    if success_count == total_count:
        print("🎉 所有测试都通过了！")
        sys.exit(0)
    else:
        print("💥 部分测试失败")
        print("\n💡 提示:")
        print("   - 单元测试: python scripts/run_tests.py")
        print("   - 集成测试: python test_docs/integration_tests/run_integration_tests.py")
        print("   - API测试: python test_docs/api_tests/run_api_tests.py")
        print("   - 性能测试: python test_docs/performance_tests/run_performance_tests.py")
        sys.exit(1)

if __name__ == "__main__":
    main()
