#!/usr/bin/env python3
"""
同步API测试脚本
"""

import requests
import time
import os
from pathlib import Path

# 配置
BASE_URL = "http://localhost:8001"
TEST_FILE_PATH = "dev-data/test_paper/paper.pdf"  # 测试文件路径

def test_sync_api():
    """测试同步API"""
    print("🚀 开始测试同步API...")
    
    # 检查测试文件是否存在
    if not os.path.exists(TEST_FILE_PATH):
        print(f"❌ 测试文件不存在: {TEST_FILE_PATH}")
        return
    
    print(f"📁 使用测试文件: {TEST_FILE_PATH}")
    
    # 测试参数
    test_cases = [
        {
            "name": "Rule模式 + 不清洗",
            "work_mode": "rule",
            "enable_cleaning": False,
            "timeout_seconds": 300
        },
        {
            "name": "Rule模式 + 清洗",
            "work_mode": "rule", 
            "enable_cleaning": True,
            "timeout_seconds": 300
        },
        {
            "name": "Auto模式 + 不清洗",
            "work_mode": "auto",
            "enable_cleaning": False,
            "timeout_seconds": 300
        }
    ]
    
    for i, test_case in enumerate(test_cases, 1):
        print(f"\n📋 测试用例 {i}: {test_case['name']}")
        test_single_case(test_case)
    
    print("\n✅ 同步API测试完成!")

def test_single_case(test_case):
    """测试单个用例"""
    try:
        start_time = time.time()
        
        # 准备请求
        with open(TEST_FILE_PATH, 'rb') as f:
            files = {'file': (os.path.basename(TEST_FILE_PATH), f, 'application/pdf')}
            data = {
                'work_mode': test_case['work_mode'],
                'enable_cleaning': test_case['enable_cleaning'],
                'timeout_seconds': test_case['timeout_seconds']
            }
            
            print(f"   📤 发送请求...")
            response = requests.post(
                f"{BASE_URL}/v1/sync/process",
                files=files,
                data=data,
                timeout=test_case['timeout_seconds'] + 60  # 给HTTP请求额外的超时时间
            )
        
        elapsed_time = time.time() - start_time
        print(f"   ⏱️  请求耗时: {elapsed_time:.2f}s")
        
        # 检查响应状态
        if response.status_code == 200:
            print(f"   ✅ 请求成功 (状态码: {response.status_code})")
            
            # 检查响应类型
            content_type = response.headers.get('content-type', '')
            
            if 'application/json' in content_type:
                # OSS存储模式：JSON响应
                json_data = response.json()
                print(f"   📊 OSS存储模式响应:")
                print(f"      - 状态码: {json_data.get('code', 'N/A')}")

                if json_data.get('code') == 200 and 'data' in json_data:
                    data = json_data['data']
                    print(f"      - OSS路径: {data.get('oss_path', 'N/A')}")
                    print(f"      - 任务ID: {data.get('task_id', 'N/A')}")
                    print(f"      - 处理时间: {data.get('processing_time', 'N/A')}s")
                    print(f"      - 文件数量: {data.get('file_count', 'N/A')}")
                else:
                    print(f"      ❌ 响应格式异常: {json_data}")
                    
            elif 'application/zip' in content_type:
                # NAS存储模式：ZIP文件流
                file_size = len(response.content)
                print(f"   📦 NAS存储模式响应:")
                print(f"      - ZIP文件大小: {file_size} bytes")
                
                # 可选：保存ZIP文件到本地
                output_filename = f"sync_test_result_{int(time.time())}.zip"
                with open(output_filename, 'wb') as f:
                    f.write(response.content)
                print(f"      - 已保存到: {output_filename}")
                
            else:
                print(f"   ⚠️  未知响应类型: {content_type}")
                print(f"      响应长度: {len(response.content)} bytes")
                
        else:
            print(f"   ❌ 请求失败 (状态码: {response.status_code})")
            try:
                error_data = response.json()
                print(f"      错误信息: {error_data}")
            except:
                print(f"      错误信息: {response.text}")
                
    except requests.exceptions.Timeout:
        print(f"   ⏰ 请求超时 (超过 {test_case['timeout_seconds'] + 60}s)")
    except requests.exceptions.ConnectionError:
        print(f"   🔌 连接失败，请确保服务正在运行在 {BASE_URL}")
    except Exception as e:
        print(f"   💥 测试异常: {e}")

def test_health_check():
    """测试健康检查接口"""
    print("\n🏥 测试同步服务健康检查...")
    
    try:
        response = requests.get(f"{BASE_URL}/v1/sync/health", timeout=10)
        
        if response.status_code == 200:
            print("   ✅ 健康检查通过")
            json_data = response.json()
            if json_data.get('code') == 200 and 'data' in json_data:
                data = json_data['data']
                print(f"      - 处理器状态: {data.get('processor_status', 'N/A')}")
                print(f"      - 存储类型: {data.get('storage_type', 'N/A')}")
                print(f"      - 最大超时: {data.get('max_timeout', 'N/A')}s")
                print(f"      - 支持模式: {data.get('supported_modes', 'N/A')}")
        else:
            print(f"   ❌ 健康检查失败 (状态码: {response.status_code})")
            
    except Exception as e:
        print(f"   💥 健康检查异常: {e}")

if __name__ == "__main__":
    # 首先测试健康检查
    test_health_check()
    
    # 然后测试同步API
    test_sync_api()
