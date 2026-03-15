#!/usr/bin/env python3
"""
VLM API测试脚本
专门测试VLM API调用，查看详细错误信息
"""

import sys
import json
import requests

# 添加项目根目录到Python路径
sys.path.insert(0, '/data/doc_cleaning')

from app.config import settings


def test_vlm_api():
    """测试VLM API调用"""
    print("🔍 测试VLM API调用...")
    print(f"API URL: {settings.vlm_api_url}")
    print(f"Model Code: {settings.vlm_model_code}")
    print(f"API Key: {settings.vlm_api_key[:20]}...")
    
    # 构造测试请求
    test_image_url = "https://test-ocr-ocr-ocr.oss-cn-beijing.aliyuncs.com/test/image/sample.jpg"
    
    messages = [{
        "role": "user",
        "content": [
            {
                "type": "text",
                "text": settings.vlm_prompt_text,
            },
            {
                "type": "image_url",
                "image_url": {
                    "url": test_image_url
                }
            }
        ]
    }]
    
    payload = {
        "model": settings.vlm_model_code,
        "messages": messages,
        "stream": False
    }
    
    headers = {
        "Authorization": f"Bearer {settings.vlm_api_key}",
        "Content-Type": "application/json; charset=UTF-8"
    }
    
    print("\n📤 发送请求...")
    print(f"Headers: {json.dumps({k: v[:50] + '...' if len(str(v)) > 50 else v for k, v in headers.items()}, indent=2)}")
    print(f"Payload: {json.dumps(payload, indent=2, ensure_ascii=False)}")
    
    try:
        response = requests.post(
            settings.vlm_api_url,
            headers=headers,
            json=payload,
            timeout=30
        )
        
        print(f"\n📥 响应状态码: {response.status_code}")
        print(f"响应头: {dict(response.headers)}")
        
        if response.content:
            try:
                response_text = response.content.decode('utf-8')
                print(f"响应内容: {response_text}")
                
                # 尝试解析JSON
                if response.headers.get('content-type', '').startswith('application/json'):
                    response_json = json.loads(response_text)
                    print(f"解析后的JSON: {json.dumps(response_json, indent=2, ensure_ascii=False)}")
                    
            except Exception as e:
                print(f"解析响应内容失败: {e}")
                print(f"原始响应: {response.content}")
        else:
            print("响应内容为空")
            
        if response.status_code == 200:
            print("✅ API调用成功")
        else:
            print(f"❌ API调用失败，状态码: {response.status_code}")
            
    except requests.exceptions.Timeout:
        print("❌ 请求超时")
    except requests.exceptions.ConnectionError:
        print("❌ 连接错误")
    except Exception as e:
        print(f"❌ 请求异常: {e}")


def test_api_connectivity():
    """测试API连通性"""
    print("\n🌐 测试API连通性...")
    
    try:
        # 简单的连通性测试
        response = requests.get(settings.vlm_api_url.replace('/v1/chat/completions', '/'), timeout=10)
        print(f"连通性测试状态码: {response.status_code}")
        print(f"连通性测试响应: {response.text[:200]}...")
    except Exception as e:
        print(f"连通性测试失败: {e}")


def main():
    """主函数"""
    print("🚀 VLM API详细测试")
    print("=" * 60)
    
    # 检查配置
    print("📋 配置检查:")
    print(f"   VLM_API_URL: {settings.vlm_api_url}")
    print(f"   VLM_MODEL_CODE: {settings.vlm_model_code}")
    print(f"   VLM_API_KEY: {'已配置' if settings.vlm_api_key else '未配置'}")
    print(f"   VLM_PROMPT_TEXT: {settings.vlm_prompt_text}")
    
    if not all([settings.vlm_api_url, settings.vlm_api_key, settings.vlm_model_code]):
        print("❌ VLM配置不完整")
        return
    
    # 测试连通性
    test_api_connectivity()
    
    # 测试API调用
    test_vlm_api()


if __name__ == "__main__":
    main()
