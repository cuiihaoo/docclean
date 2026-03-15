#!/usr/bin/env python3
"""
重试机制端到端测试
通过HTTP API测试完整的重试流程
"""

import asyncio
import aiohttp
import time
import tempfile
import os
import sys
from pathlib import Path
from datetime import datetime

# 添加项目根目录到Python路径
sys.path.insert(0, '/data/doc_cleaning')

# 测试配置
BASE_URL = "http://127.0.0.1:8001"
MAX_RETRIES = 2
TASK_TIMEOUT = 60  # 任务超时时间（秒）


class RetryE2ETester:
    """重试机制端到端测试器"""
    
    def __init__(self):
        self.session = None
        self.test_results = []
    
    async def __aenter__(self):
        self.session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30))
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()
    
    async def _create_corrupted_file(self, file_type: str = "pdf") -> Path:
        """创建损坏的文件用于测试重试"""
        temp_dir = Path(tempfile.mkdtemp())
        file_path = temp_dir / f"corrupted.{file_type}"
        with open(file_path, 'wb') as f:
            f.write(b"This is not a valid file content - should trigger retry")
        return file_path
    
    async def _submit_task(self, file_path: Path, work_mode: str = "rule") -> str:
        """提交任务并返回task_id"""
        try:
            with open(file_path, 'rb') as f:
                data = aiohttp.FormData()
                data.add_field('file', f, filename=file_path.name)
                data.add_field('work_mode', work_mode)
                data.add_field('enable_cleaning', 'false')
                data.add_field('timeout_seconds', str(TASK_TIMEOUT))
                data.add_field('max_retries', str(MAX_RETRIES))
                
                async with self.session.post(f"{BASE_URL}/v1/async/submit", data=data) as response:
                    if response.status == 200:
                        result = await response.json()
                        if result.get('code') == 200:  # 统一响应格式
                            return result['data']['task_id']
            return None
        except Exception as e:
            print(f"❌ 任务提交异常: {e}")
            return None
    
    async def _monitor_task(self, task_id: str) -> dict:
        """监控任务直到完成"""
        start_time = time.time()
        
        while time.time() - start_time < TASK_TIMEOUT:
            try:
                async with self.session.get(f"{BASE_URL}/v1/async/status/{task_id}") as response:
                    if response.status == 200:
                        result = await response.json()
                        if result.get('code') == 200:  # 统一响应格式
                            data = result['data']
                            status = data.get('status_name', 'unknown')
                            retry_count = data.get('retry_count', 0)
                            progress = data.get('progress', 0)
                            
                            print(f"📊 任务状态: {status} - 重试次数: {retry_count} - 进度: {progress}%")
                            
                            if status in ['completed', 'failed', 'timeout']:
                                return {
                                    'task_id': task_id,
                                    'final_status': status,
                                    'retry_count': retry_count,
                                    'error_message': data.get('error_message'),
                                    'total_time': time.time() - start_time,
                                    'progress': progress
                                }
            except Exception as e:
                print(f"❌ 状态查询异常: {e}")
                break
            
            await asyncio.sleep(3)  # 3秒间隔查询
        
        # 超时情况
        return {
            'task_id': task_id,
            'final_status': 'monitor_timeout',
            'retry_count': 0,
            'error_message': '监控超时',
            'total_time': TASK_TIMEOUT,
            'progress': 0
        }
    
    async def test_corrupted_file_retry(self):
        """测试损坏文件的重试机制"""
        print("🧪 测试损坏文件重试机制")
        print("=" * 50)
        
        # 创建损坏的PDF文件
        file_path = await self._create_corrupted_file("pdf")
        
        try:
            # 提交任务
            print(f"📤 提交损坏PDF任务: {file_path.name}")
            task_id = await self._submit_task(file_path)
            if not task_id:
                print("❌ 任务提交失败")
                self.test_results.append(("损坏文件重试", False, "任务提交失败"))
                return False
            
            print(f"✅ 任务提交成功: {task_id}")
            
            # 监控任务
            result = await self._monitor_task(task_id)
            
            # 分析结果
            print("\n📊 测试结果:")
            print(f"   任务ID: {result['task_id']}")
            print(f"   最终状态: {result['final_status']}")
            print(f"   重试次数: {result['retry_count']}")
            print(f"   错误信息: {result.get('error_message', 'None')}")
            print(f"   总耗时: {result['total_time']:.2f}s")
            
            # 判断重试机制是否工作
            if result['retry_count'] > 0:
                print("✅ 重试机制已触发")
                self.test_results.append(("损坏文件重试", True, f"重试{result['retry_count']}次"))
                return True
            else:
                print("⚠️  重试机制未触发")
                self.test_results.append(("损坏文件重试", False, "重试机制未触发"))
                return False
                
        finally:
            # 清理临时文件
            try:
                if file_path.exists():
                    file_path.unlink()
                if file_path.parent.exists():
                    file_path.parent.rmdir()
            except:
                pass
    
    async def test_service_availability(self):
        """测试服务可用性"""
        print("\n🔍 测试服务可用性")
        print("-" * 30)
        
        try:
            # 测试健康检查端点
            async with self.session.get(f"{BASE_URL}/health/") as response:
                if response.status == 200:
                    print("✅ 健康检查端点正常")
                    self.test_results.append(("服务健康检查", True, "端点正常"))
                    return True
                else:
                    print(f"⚠️  健康检查异常: HTTP {response.status}")
                    self.test_results.append(("服务健康检查", False, f"HTTP {response.status}"))
                    return False
        except Exception as e:
            print(f"❌ 服务连接失败: {e}")
            self.test_results.append(("服务健康检查", False, f"连接失败: {e}"))
            return False
    
    async def run_all_tests(self):
        """运行所有端到端测试"""
        print("🚀 开始重试机制端到端测试")
        print(f"🔧 服务地址: {BASE_URL}")
        print(f"🔄 最大重试次数: {MAX_RETRIES}")
        print(f"⏰ 开始时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        
        # 检查服务状态
        if not await self.test_service_availability():
            print("❌ 服务不可用，测试终止")
            return False
        
        # 运行重试测试
        tests = [
            ("损坏文件重试机制", self.test_corrupted_file_retry)
        ]
        
        passed_count = 0
        for test_name, test_func in tests:
            try:
                print(f"\n🧪 运行测试: {test_name}")
                if await test_func():
                    passed_count += 1
                    print(f"✅ {test_name} 测试通过")
                else:
                    print(f"❌ {test_name} 测试失败")
            except Exception as e:
                print(f"💥 {test_name} 测试异常: {e}")
        
        # 输出详细结果
        total_count = len(tests)
        print(f"\n📊 测试结果汇总:")
        for test_name, passed, description in self.test_results:
            status = "✅" if passed else "❌"
            print(f"   {status} {test_name}: {description}")
        
        print(f"\n🎯 总计: {passed_count}/{total_count} 个测试通过")
        print(f"⏰ 完成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        
        if passed_count == total_count:
            print("🎉 重试机制端到端测试通过！")
            return True
        else:
            print("❌ 重试机制端到端测试失败")
            return False


async def check_service():
    """检查服务状态"""
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(f"{BASE_URL}/docs", timeout=aiohttp.ClientTimeout(total=5)) as response:
                if response.status == 200:
                    print("✅ 异步服务正常")
                    return True
                else:
                    print(f"⚠️  异步服务响应异常: HTTP {response.status}")
                    return False
    except Exception as e:
        print(f"❌ 异步服务连接失败: {e}")
        return False


async def main():
    """主函数"""
    print("🔍 重试机制端到端测试")
    
    # 检查服务状态
    if not await check_service():
        print("❌ 服务不可用，测试终止")
        return
    
    # 运行端到端测试
    async with RetryE2ETester() as tester:
        success = await tester.run_all_tests()
        
        if success:
            print("\n🎉 所有端到端测试通过！")
        else:
            print("\n❌ 端到端测试失败")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n⚠️  测试被用户中断")
    except Exception as e:
        print(f"💥 测试执行异常: {e}")
        import traceback
        traceback.print_exc()
