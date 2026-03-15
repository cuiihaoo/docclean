#!/usr/bin/env python3
"""
单元测试专用运行脚本
只运行tests/目录下的单元测试，与VSCode unittest发现保持一致
"""

import sys
import os
import subprocess
import argparse
import unittest
from pathlib import Path

# 添加项目根目录到Python路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

def run_unittest_discover(test_dir, pattern="test_*.py", verbose=False):
    """运行unittest发现测试"""
    print(f"\n{'='*60}")
    print(f"🧪 运行 {test_dir} 中的测试")
    print(f"{'='*60}")
    
    # 构建unittest命令
    cmd = [
        sys.executable, "-m", "unittest", "discover",
        "-s", str(test_dir),
        "-p", pattern
    ]
    
    if verbose:
        cmd.append("-v")
    
    print(f"命令: {' '.join(cmd)}")
    print()
    
    try:
        result = subprocess.run(cmd, cwd=project_root, check=True)
        print(f"\n✅ {test_dir} 测试 - 成功")
        return True
    except subprocess.CalledProcessError as e:
        print(f"\n❌ {test_dir} 测试 - 失败 (退出码: {e.returncode})")
        return False

def run_specific_test(test_module, verbose=False):
    """运行特定的测试模块"""
    print(f"\n{'='*60}")
    print(f"🧪 运行测试模块: {test_module}")
    print(f"{'='*60}")
    
    cmd = [sys.executable, "-m", "unittest"]
    if verbose:
        cmd.append("-v")
    cmd.append(test_module)
    
    print(f"命令: {' '.join(cmd)}")
    print()
    
    try:
        result = subprocess.run(cmd, cwd=project_root, check=True)
        print(f"\n✅ {test_module} - 成功")
        return True
    except subprocess.CalledProcessError as e:
        print(f"\n❌ {test_module} - 失败 (退出码: {e.returncode})")
        return False

def main():
    parser = argparse.ArgumentParser(description="运行单元测试")
    parser.add_argument("--verbose", "-v", action="store_true", help="详细输出")
    parser.add_argument("--pattern", "-p", default="test_*.py", help="测试文件模式")
    parser.add_argument("--module", "-m", help="运行特定的测试模块")

    args = parser.parse_args()
    
    success_count = 0
    total_count = 0
    
    if args.module:
        # 运行特定模块
        total_count = 1
        if run_specific_test(args.module, args.verbose):
            success_count = 1
    else:
        # 运行tests/目录下的所有单元测试
        test_dir = "tests"
        if Path(test_dir).exists():
            total_count = 1
            if run_unittest_discover(test_dir, args.pattern, args.verbose):
                success_count = 1
        else:
            print(f"❌ 单元测试目录 {test_dir} 不存在")
            sys.exit(1)
    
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
        sys.exit(1)

if __name__ == "__main__":
    main()
