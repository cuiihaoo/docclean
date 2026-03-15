#!/usr/bin/env python3
"""
OSS存储集成测试
测试完整的OSS存储工作流程
"""

import os
import sys
import time
import requests
import tempfile
import argparse
from pathlib import Path

# 添加项目根目录到Python路径
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

# API基础URL
BASE_URL = "http://localhost:8001"

def check_oss_config():
    """检查OSS配置是否完整"""
    try:
        # 确保项目路径在Python路径中
        import sys
        import os
        current_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        if current_dir not in sys.path:
            sys.path.insert(0, current_dir)

        from app.config import settings

        # 检查必需的OSS配置
        required_configs = [
            ('OSS_ENDPOINT', settings.oss_endpoint),
            ('OSS_ACCESS_KEY_ID', settings.oss_access_key_id),
            ('OSS_ACCESS_KEY_SECRET', settings.oss_access_key_secret),
            ('OSS_BUCKET_NAME', settings.oss_bucket_name)
        ]

        missing_configs = []
        for config_name, config_value in required_configs:
            if not config_value:
                missing_configs.append(config_name)

        if missing_configs:
            print(f"❌ 缺少OSS配置: {missing_configs}")
            print("请在 .env 文件中配置以下参数:")
            for config_name in missing_configs:
                print(f"   {config_name}=your_value")
            return False

        print("✅ OSS配置完整")
        print(f"   存储类型: {settings.storage_type}")
        print(f"   存储桶: {settings.oss_bucket_name}")
        print(f"   业务目录: {settings.oss_bid}")
        print(f"   端点: {settings.oss_endpoint}")
        return True

    except Exception as e:
        print(f"❌ 检查OSS配置失败: {e}")
        return False

def check_api_service():
    """检查API服务是否运行"""
    try:
        response = requests.get(f"{BASE_URL}/info", timeout=5)
        if response.status_code == 200:
            info = response.json()
            print(f"✅ API服务运行正常")
            
            # 检查存储统计信息
            if 'data' in info and 'storage_stats' in info['data']:
                storage_stats = info['data']['storage_stats']
                storage_type = storage_stats.get('storage_type', 'unknown')
                print(f"   存储类型: {storage_type}")
                
                if storage_type == 'oss':
                    print(f"   OSS存储桶: {storage_stats.get('bucket_name', 'N/A')}")
                    print(f"   业务目录: {storage_stats.get('bid', 'N/A')}")
                    return True
                else:
                    print(f"⚠️ 当前存储类型为 {storage_type}，不是OSS")
                    return False
            else:
                print("⚠️ 无法获取存储统计信息")
                return False
        else:
            print(f"❌ API服务响应异常: {response.status_code}")
            return False
    except requests.exceptions.RequestException as e:
        print(f"❌ API服务连接失败: {e}")
        return False

def create_test_file():
    """创建测试文件"""
    test_content = """
    这是一个OSS存储集成测试文件。
    
    测试内容包括：
    1. 文件上传到OSS
    2. 异步任务处理
    3. 结果文件存储到OSS
    4. OSS路径返回
    
    测试时间: {time}
    """.format(time=time.strftime("%Y-%m-%d %H:%M:%S"))
    
    # 创建临时文件
    temp_file = tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False, encoding='utf-8')
    temp_file.write(test_content)
    temp_file.close()
    
    return temp_file.name

def test_oss_workflow():
    """测试完整的OSS工作流程"""
    print("\n🚀 开始OSS存储集成测试")
    print("=" * 60)
    
    # 1. 创建测试文件
    print("📁 创建测试文件...")
    test_file_path = create_test_file()
    print(f"   测试文件: {test_file_path}")
    
    try:
        # 2. 提交任务
        print("\n📤 提交文件处理任务...")
        with open(test_file_path, 'rb') as f:
            files = {'file': (Path(test_file_path).name, f, 'text/plain')}
            data = {
                'work_mode': 'rule',
                'enable_cleaning': False,
                'timeout_seconds': 300,
                'max_retries': 3
            }
            
            response = requests.post(f"{BASE_URL}/v1/async/submit", files=files, data=data)
        
        if response.status_code != 200:
            print(f"❌ 任务提交失败: {response.status_code}")
            print(f"   响应内容: {response.text}")
            return False
        
        result = response.json()
        if result.get('code') != 200:
            print(f"❌ 任务提交失败: {result}")
            return False
        
        task_id = result['data']['task_id']
        print(f"✅ 任务提交成功: {task_id}")
        
        # 3. 等待任务完成
        print("\n⏳ 等待任务处理...")
        max_wait = 120  # 最多等待2分钟
        start_time = time.time()
        
        while time.time() - start_time < max_wait:
            response = requests.get(f"{BASE_URL}/v1/async/status/{task_id}")
            if response.status_code == 200:
                data = response.json()
                if data.get('code') == 200:
                    task_data = data['data']
                    status = task_data['status_name']
                    progress = task_data.get('progress', 0)
                    
                    print(f"   状态: {status}, 进度: {progress}%")
                    
                    if status == 'completed':
                        print("✅ 任务处理完成")
                        break
                    elif status in ['failed', 'timeout']:
                        print(f"❌ 任务处理失败: {status}")
                        if 'error_message' in task_data:
                            print(f"   错误信息: {task_data['error_message']}")
                        return False
            
            time.sleep(2)
        else:
            print("❌ 任务处理超时")
            return False
        
        # 4. 测试下载接口
        print("\n📥 测试下载接口...")
        download_response = requests.get(f"{BASE_URL}/v1/async/download/{task_id}")
        
        if download_response.status_code != 200:
            print(f"❌ 下载请求失败: {download_response.status_code}")
            return False
        
        # 检查响应类型
        content_type = download_response.headers.get('content-type', '')
        
        if 'application/json' in content_type:
            # OSS存储模式
            json_data = download_response.json()
            if json_data.get('code') == 200 and 'oss_path' in json_data.get('data', {}):
                oss_path = json_data['data']['oss_path']
                print(f"✅ OSS存储路径返回成功: {oss_path}")
                
                # 验证OSS路径格式
                if oss_path.endswith('/'):
                    print("✅ OSS路径格式正确")
                else:
                    print("⚠️ OSS路径格式异常（应以/结尾）")
                
                # 解析路径信息
                path_parts = oss_path.strip('/').split('/')
                if len(path_parts) >= 3:
                    bucket, bid, task_dir = path_parts[0], path_parts[1], path_parts[2]
                    print(f"   存储桶: {bucket}")
                    print(f"   业务目录: {bid}")
                    print(f"   任务目录: {task_dir}")
                
                return True
            else:
                print(f"❌ OSS路径返回格式错误: {json_data}")
                return False
        else:
            print(f"❌ 期望JSON响应，但收到: {content_type}")
            return False
    
    finally:
        # 清理测试文件
        try:
            os.unlink(test_file_path)
        except:
            pass

def main():
    """主函数"""
    global BASE_URL

    parser = argparse.ArgumentParser(description='OSS存储集成测试')
    parser.add_argument('--base-url', default=BASE_URL, help='API基础URL')
    parser.add_argument('--skip-config-check', action='store_true', help='跳过OSS配置检查')
    args = parser.parse_args()

    BASE_URL = args.base_url
    
    print("🧪 OSS存储集成测试")
    print("=" * 60)
    
    # 检查OSS配置
    if not args.skip_config_check:
        if not check_oss_config():
            print("\n💡 请在 .env 文件中配置OSS参数")
            return False
    
    # 检查API服务
    if not check_api_service():
        print("\n💡 请确保:")
        print("   1. API服务正在运行")
        print("   2. 存储类型配置为OSS")
        print("   3. OSS配置正确")
        return False
    
    # 运行集成测试
    success = test_oss_workflow()
    
    print("\n" + "=" * 60)
    if success:
        print("🎉 OSS存储集成测试通过！")
        print("\n✅ 验证的功能:")
        print("   - 文件上传到临时存储")
        print("   - 异步任务处理")
        print("   - 结果文件上传到OSS")
        print("   - OSS存储路径返回")
        return True
    else:
        print("❌ OSS存储集成测试失败")
        return False

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
