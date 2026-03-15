#!/usr/bin/env python3
"""
异步API测试 - 集成版本
包含测试用例和运行脚本功能
"""

import unittest
import requests
import time
import tempfile
import sys
import os
import argparse
from pathlib import Path

# 添加项目根目录到Python路径
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

# API基础URL
BASE_URL = "http://localhost:8001"

def check_api_service(base_url=BASE_URL):
    """检查API服务是否运行"""
    try:
        response = requests.get(f"{base_url}/info", timeout=5)
        if response.status_code == 200:
            print(f"✅ API服务运行正常 ({base_url})")
            return True
        else:
            print(f"❌ API服务响应异常: {response.status_code}")
            return False
    except requests.exceptions.RequestException as e:
        print(f"❌ API服务连接失败: {e}")
        return False

class TestAsyncAPI(unittest.TestCase):
    """异步API测试类"""

    @classmethod
    def setUpClass(cls):
        """测试类初始化"""
        global BASE_URL
        # 从环境变量或命令行参数获取BASE_URL
        BASE_URL = os.environ.get('API_BASE_URL', BASE_URL)
        
        # 检查API服务
        if not check_api_service(BASE_URL):
            raise unittest.SkipTest("API服务不可用，跳过测试")

    def test_health_check(self):
        """测试健康检查"""
        response = requests.get(f"{BASE_URL}/health/")
        self.assertEqual(response.status_code, 200)
        
        data = response.json()
        # 验证新的统一响应格式
        self.assertIn("code", data)
        self.assertIn("message", data)
        self.assertIn("data", data)
        self.assertEqual(data["code"], 200)
        self.assertIn("checks", data["data"])
    
    def test_system_info(self):
        """测试系统信息"""
        response = requests.get(f"{BASE_URL}/info")
        self.assertEqual(response.status_code, 200)
        
        data = response.json()
        # 验证新的统一响应格式
        self.assertIn("code", data)
        self.assertIn("message", data)
        self.assertIn("data", data)
        self.assertEqual(data["code"], 200)

        # 验证系统信息在data字段中
        system_info = data["data"]
        self.assertIn("api_version", system_info)
        self.assertIn("supported_formats", system_info)
        self.assertIn("work_modes", system_info)
        self.assertIn("max_file_size_mb", system_info)
        
        # 验证支持的工作模式
        expected_modes = ["rule", "ocr", "auto"]
        self.assertTrue(all(mode in system_info["work_modes"] for mode in expected_modes))
    
    def _submit_test_task(self):
        """提交测试任务的辅助方法"""
        # 创建测试文件
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
            f.write("这是一个测试文档内容。\n包含多行文本。\n用于测试异步处理功能。")
            test_file_path = f.name

        try:
            with open(test_file_path, 'rb') as f:
                files = {'file': ('test.txt', f, 'text/plain')}
                data = {
                    'work_mode': 'rule',
                    'enable_cleaning': 'false',
                    'timeout_seconds': '300',
                    'max_retries': '3'
                }
                
                response = requests.post(f"{BASE_URL}/v1/async/submit", files=files, data=data)
                self.assertEqual(response.status_code, 200)
                
                result = response.json()
                # 验证新的统一响应格式
                self.assertIn('code', result)
                self.assertIn('message', result)
                self.assertIn('data', result)
                self.assertEqual(result['code'], 200)
                self.assertIn('task_id', result['data'])

                return result['data']['task_id']
        finally:
            # 清理测试文件
            if os.path.exists(test_file_path):
                os.unlink(test_file_path)

    def test_task_submit(self):
        """测试任务提交"""
        task_id = self._submit_test_task()
        self.assertIsNotNone(task_id)
        self.assertTrue(len(task_id) > 0)

    def test_task_status(self):
        """测试任务状态查询"""
        task_id = self._submit_test_task()
        
        # 查询任务状态
        response = requests.get(f"{BASE_URL}/v1/async/status/{task_id}")
        self.assertEqual(response.status_code, 200)
        
        data = response.json()
        # 验证新的统一响应格式
        self.assertIn('code', data)
        self.assertIn('message', data)
        self.assertIn('data', data)
        self.assertEqual(data['code'], 200)

        task_data = data['data']
        self.assertIn('id', task_data)
        self.assertIn('status_name', task_data)
        self.assertIn('progress', task_data)
        self.assertEqual(task_data['id'], task_id)

    def test_task_download(self):
        """测试结果下载（如果任务完成）"""
        task_id = self._submit_test_task()
        
        # 等待任务处理（最多30秒）
        max_wait = 30
        start_time = time.time()
        
        while time.time() - start_time < max_wait:
            response = requests.get(f"{BASE_URL}/v1/async/status/{task_id}")
            if response.status_code == 200:
                data = response.json()
                # 验证响应格式
                self.assertEqual(data['code'], 200)
                status = data['data']['status_name']

                if status == 'completed':
                    # 测试下载（支持NAS和OSS两种存储方式）
                    download_response = requests.get(f"{BASE_URL}/v1/async/download/{task_id}")
                    self.assertEqual(download_response.status_code, 200)

                    # 检查响应类型
                    content_type = download_response.headers.get('content-type', '')

                    if 'application/json' in content_type:
                        # OSS存储模式：返回JSON格式的OSS路径
                        json_data = download_response.json()
                        self.assertEqual(json_data['code'], 200)
                        self.assertIn('data', json_data)
                        self.assertIn('oss_path', json_data['data'])

                        oss_path = json_data['data']['oss_path']
                        self.assertTrue(oss_path.endswith('/'))
                        print(f"✅ OSS存储模式 - 文件路径: {oss_path}")

                    elif 'application/zip' in content_type:
                        # NAS存储模式：返回ZIP文件流
                        self.assertTrue(len(download_response.content) > 0)
                        print(f"✅ NAS存储模式 - ZIP文件大小: {len(download_response.content)} bytes")

                    else:
                        # 兼容其他可能的响应类型
                        self.assertTrue(len(download_response.content) > 0)
                        print(f"⚠️ 未知响应类型: {content_type}, 内容长度: {len(download_response.content)}")

                    return
                elif status in ['failed', 'timeout']:
                    self.skipTest(f"任务处理失败: {status}")
                    return
            
            time.sleep(1)
        
        self.skipTest("任务处理超时，跳过下载测试")

    def test_invalid_task_id(self):
        """测试无效任务ID"""
        invalid_task_id = "invalid-task-id-12345"

        response = requests.get(f"{BASE_URL}/v1/async/status/{invalid_task_id}")
        self.assertEqual(response.status_code, 404)

    def test_file_upload_validation(self):
        """测试文件上传验证"""
        # 测试空文件
        files = {'file': ('empty.txt', b'', 'text/plain')}
        data = {'work_mode': 'rule', 'enable_cleaning': 'false'}

        response = requests.post(f"{BASE_URL}/v1/async/submit", files=files, data=data)
        # 应该返回400或422错误
        self.assertIn(response.status_code, [400, 422])

    def test_complete_workflow(self):
        """测试完整工作流程"""
        print("\n🔄 测试完整工作流程...")
        
        # 1. 提交任务
        task_id = self._submit_test_task()
        print(f"✅ 任务提交成功: {task_id}")
        
        # 2. 监控任务进度
        max_wait = 60
        start_time = time.time()
        last_status = None
        
        while time.time() - start_time < max_wait:
            response = requests.get(f"{BASE_URL}/v1/async/status/{task_id}")
            self.assertEqual(response.status_code, 200)
            
            data = response.json()
            # 验证响应格式
            self.assertEqual(data['code'], 200)
            status = data['data']['status_name']
            progress = data['data'].get('progress', 0)
            
            if status != last_status:
                print(f"📊 任务状态: {status} ({progress}%)")
                last_status = status
            
            if status == 'completed':
                print("🎉 任务完成")
                return
            elif status in ['failed', 'timeout']:
                self.fail(f"任务处理失败: {status}")
            
            time.sleep(2)
        
        self.fail("任务处理超时")

def main():
    """主函数 - 支持命令行参数"""
    global BASE_URL

    parser = argparse.ArgumentParser(description='异步API测试')
    parser.add_argument('--base-url', default=BASE_URL, help='API基础URL')
    parser.add_argument('--verbose', '-v', action='store_true', help='详细输出')
    parser.add_argument('--skip-check', action='store_true', help='跳过服务检查')

    args = parser.parse_args()

    # 设置全局BASE_URL
    BASE_URL = args.base_url
    os.environ['API_BASE_URL'] = BASE_URL
    
    print("🌐 异步API测试")
    print("=" * 60)
    print(f"API地址: {BASE_URL}")
    
    # 检查API服务
    if not args.skip_check:
        if not check_api_service(BASE_URL):
            print("\n❌ API服务不可用，请先启动服务")
            print("启动命令: python -m app.async_app")
            return False
    
    # 运行测试
    print("\n🧪 开始运行测试...")
    
    # 配置unittest
    verbosity = 2 if args.verbose else 1
    
    # 创建测试套件
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromTestCase(TestAsyncAPI)
    
    # 运行测试
    runner = unittest.TextTestRunner(verbosity=verbosity)
    result = runner.run(suite)
    
    # 输出结果
    print("\n" + "=" * 60)
    if result.wasSuccessful():
        print("🎉 所有测试通过")
        return True
    else:
        print(f"❌ 测试失败: {len(result.failures)} 个失败, {len(result.errors)} 个错误")
        return False

if __name__ == '__main__':
    success = main()
    sys.exit(0 if success else 1)
