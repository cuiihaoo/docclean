#!/usr/bin/env python3
"""
OSS访问测试脚本
测试OSS预签名URL的可访问性
"""

import sys
import requests
from urllib.parse import urlparse

# 添加项目根目录到Python路径
sys.path.insert(0, '/data/doc_cleaning')

from app.config import settings
from app.utils.oss_client import create_oss_client


def test_oss_url_access():
    """测试OSS URL访问"""
    print("🔍 测试OSS预签名URL访问...")
    
    try:
        # 创建OSS客户端
        oss_client = create_oss_client(
            endpoint=settings.oss_endpoint,
            access_key_id=settings.oss_access_key_id,
            access_key_secret=settings.oss_access_key_secret,
            bucket_name=settings.oss_bucket_name,
            bid=settings.oss_bid
        )
        
        # 生成测试预签名URL
        test_object_key = "test/image/sample.jpg"
        presigned_url = oss_client.generate_presigned_url(test_object_key, expires=3600)
        
        print(f"生成的预签名URL: {presigned_url}")
        
        # 测试URL访问
        print("\n📤 测试预签名URL访问...")
        response = requests.get(presigned_url, timeout=30)
        
        print(f"状态码: {response.status_code}")
        print(f"响应头: {dict(response.headers)}")
        
        if response.status_code == 200:
            print(f"✅ 预签名URL访问成功，文件大小: {len(response.content)} 字节")
            return True
        elif response.status_code == 404:
            print("❌ 文件不存在 (404)")
            return False
        elif response.status_code == 403:
            print("❌ 访问被拒绝 (403)")
            print("可能原因：")
            print("  - OSS Bucket权限设置问题")
            print("  - 预签名URL权限不足")
            print("  - IP访问限制")
            return False
        else:
            print(f"❌ 访问失败，状态码: {response.status_code}")
            if response.content:
                print(f"响应内容: {response.content.decode('utf-8', errors='ignore')}")
            return False
            
    except Exception as e:
        print(f"❌ 测试异常: {e}")
        return False


def test_public_image_url():
    """测试使用公开的图片URL"""
    print("\n🌐 测试使用公开图片URL调用VLM...")
    
    # 使用一个公开可访问的图片URL
    public_image_url = "https://inews.gtimg.com/om_bt/ODwP4d0lrmrwPtmpGU1D6ppY5p_7XfFut8cNJ0EGcUpzAAA/641"
    
    print(f"测试图片URL: {public_image_url}")
    
    # 先测试图片URL是否可访问
    try:
        img_response = requests.get(public_image_url, timeout=10)
        print(f"图片URL访问状态: {img_response.status_code}")
        if img_response.status_code != 200:
            print("❌ 图片URL不可访问")
            return False
    except Exception as e:
        print(f"❌ 图片URL访问失败: {e}")
        return False
    
    # 构造VLM请求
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
                    "url": public_image_url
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
    
    try:
        response = requests.post(
            settings.vlm_api_url,
            headers=headers,
            json=payload,
            timeout=60
        )
        
        print(f"VLM响应状态码: {response.status_code}")
        
        if response.status_code == 200:
            response_data = response.json()
            content = response_data.get("choices", [{}])[0].get("message", {}).get("content", "")
            print(f"✅ VLM调用成功!")
            print(f"图片描述: {content}")
            return True
        else:
            print(f"❌ VLM调用失败: {response.status_code}")
            if response.content:
                print(f"错误响应: {response.content.decode('utf-8')}")
            return False
            
    except Exception as e:
        print(f"❌ VLM调用异常: {e}")
        return False


def main():
    """主函数"""
    print("🚀 OSS访问和VLM测试")
    print("=" * 60)
    
    # 测试OSS URL访问
    oss_ok = test_oss_url_access()
    
    # 测试公开图片URL
    public_ok = test_public_image_url()
    
    print("\n" + "=" * 60)
    print("📊 测试结果:")
    print(f"   OSS预签名URL访问: {'✅ 成功' if oss_ok else '❌ 失败'}")
    print(f"   公开图片VLM调用: {'✅ 成功' if public_ok else '❌ 失败'}")
    
    if not oss_ok:
        print("\n💡 OSS访问问题解决建议:")
        print("   1. 检查OSS Bucket是否设置为公开读")
        print("   2. 确认图片文件已正确上传到OSS")
        print("   3. 检查OSS访问策略和IP白名单")
        print("   4. 验证OSS预签名URL生成逻辑")
    
    if public_ok and not oss_ok:
        print("\n✅ VLM服务本身正常，问题在于OSS图片访问权限")


if __name__ == "__main__":
    main()
