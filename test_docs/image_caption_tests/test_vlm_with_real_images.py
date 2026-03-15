#!/usr/bin/env python3
"""
使用真实OSS图片测试VLM功能
"""

import sys
import requests
import json

# 添加项目根目录到Python路径
sys.path.insert(0, '/data/doc_cleaning')

from app.config import settings
from app.utils.oss_client import create_oss_client


def test_vlm_with_real_oss_image():
    """使用真实的OSS图片测试VLM"""
    print("🖼️ 使用真实OSS图片测试VLM...")
    
    try:
        # 创建OSS客户端
        oss_client = create_oss_client(
            endpoint=settings.oss_endpoint,
            access_key_id=settings.oss_access_key_id,
            access_key_secret=settings.oss_access_key_secret,
            bucket_name=settings.oss_bucket_name,
            bid=settings.oss_bid
        )
        
        # 找到第一个图片文件
        import oss2
        bucket = oss_client.bucket
        image_key = None
        
        for obj in bucket.list_objects().object_list:
            if obj.key.endswith(('.jpg', '.jpeg', '.png')):
                image_key = obj.key
                break
        
        if not image_key:
            print("❌ 未找到图片文件")
            return False
        
        print(f"找到图片文件: {image_key}")
        
        # 生成预签名URL
        presigned_url = oss_client.generate_presigned_url(image_key, expires=3600)
        print(f"预签名URL: {presigned_url}")
        
        # 测试图片访问
        print("\n📤 测试图片访问...")
        img_response = requests.get(presigned_url, timeout=10)
        print(f"图片访问状态: {img_response.status_code}")
        print(f"图片大小: {len(img_response.content)} 字节")
        
        if img_response.status_code != 200:
            print("❌ 图片访问失败")
            return False
        
        # 测试VLM调用
        print("\n🤖 测试VLM调用...")
        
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
                        "url": presigned_url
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
        
        print(f"VLM请求URL: {settings.vlm_api_url}")
        print(f"VLM模型: {settings.vlm_model_code}")
        
        vlm_response = requests.post(
            settings.vlm_api_url,
            headers=headers,
            json=payload,
            timeout=120
        )
        
        print(f"VLM响应状态码: {vlm_response.status_code}")
        
        if vlm_response.status_code == 200:
            response_data = vlm_response.json()
            content = response_data.get("choices", [{}])[0].get("message", {}).get("content", "")
            print(f"✅ VLM调用成功!")
            print(f"图片描述: {content}")
            return True
        else:
            print(f"❌ VLM调用失败")
            error_content = vlm_response.content.decode('utf-8') if vlm_response.content else "无响应内容"
            print(f"错误响应: {error_content}")
            return False
            
    except Exception as e:
        print(f"❌ 测试异常: {e}")
        return False


def test_image_processing_service_with_real_data():
    """使用真实数据测试图片处理服务"""
    print("\n🔧 使用真实数据测试图片处理服务...")
    
    try:
        from app.services.image_processing_service import create_image_processing_service
        
        # 创建图片处理服务
        image_service = create_image_processing_service()
        if not image_service:
            print("❌ 图片处理服务创建失败")
            return False
        
        # 获取真实的图片文件
        oss_client = create_oss_client(
            endpoint=settings.oss_endpoint,
            access_key_id=settings.oss_access_key_id,
            access_key_secret=settings.oss_access_key_secret,
            bucket_name=settings.oss_bucket_name,
            bid=settings.oss_bid
        )
        
        import oss2
        bucket = oss_client.bucket
        real_images = []
        
        for obj in bucket.list_objects().object_list:
            if obj.key.endswith(('.jpg', '.jpeg', '.png')) and len(real_images) < 2:
                # 提取文件名
                filename = obj.key.split('/')[-1]
                real_images.append(filename)
        
        if not real_images:
            print("❌ 未找到图片文件")
            return False
        
        print(f"找到的图片文件: {real_images}")
        
        # 创建测试JSON数据
        test_json_data = {
            "data_type": "pdf",
            "id": 1942771966356365300,
            "title": "real_test_document",
            "content": [
                {
                    "section_id": 1,
                    "section_title": "真实测试章节",
                    "section_content": f"包含真实图片：<img src=\"image/{real_images[0]}\">待替换的图片描述</img>",
                    "title_level": 1,
                    "page_num": [0],
                    "text_bbox": [[50, 100, 500, 200]],
                    "related_images": real_images
                }
            ]
        }
        
        # 使用真实的任务ID（从现有的OSS路径中提取）
        real_task_id = None
        for obj in bucket.list_objects().object_list:
            if obj.key.startswith('test/') and '/' in obj.key[5:]:
                # 提取任务ID，格式如: test/02b92855-31f6-4ecf-8f02-2761eb98ab30/...
                parts = obj.key.split('/')
                if len(parts) >= 2:
                    real_task_id = parts[1]
                    break
        
        if not real_task_id:
            print("❌ 未找到真实的任务ID")
            return False
        
        print(f"使用真实任务ID: {real_task_id}")
        
        # 处理图片
        processed_data = image_service.process_document_images(test_json_data, real_task_id)
        
        print("✅ 图片处理完成")
        
        # 检查结果
        for item in processed_data.get("content", []):
            related_images = item.get("related_images", [])
            section_content = item.get("section_content", "")
            
            print(f"章节 {item['section_id']}:")
            print(f"  related_images: {related_images}")
            print(f"  section_content: {section_content[:200]}...")
            
            # 检查是否转换为预签名URL
            has_presigned_urls = any(img.startswith("http") for img in related_images)
            print(f"  预签名URL转换: {'✅' if has_presigned_urls else '❌'}")
        
        return True
        
    except Exception as e:
        print(f"❌ 测试异常: {e}")
        return False


def main():
    """主函数"""
    print("🚀 真实OSS图片VLM测试")
    print("=" * 60)
    
    # 测试VLM调用
    vlm_ok = test_vlm_with_real_oss_image()
    
    # 测试图片处理服务
    service_ok = test_image_processing_service_with_real_data()
    
    print("\n" + "=" * 60)
    print("📊 测试结果:")
    print(f"   VLM调用: {'✅ 成功' if vlm_ok else '❌ 失败'}")
    print(f"   图片处理服务: {'✅ 成功' if service_ok else '❌ 失败'}")
    
    overall_success = vlm_ok and service_ok
    print(f"\n🎯 总体结果: {'✅ 全部通过' if overall_success else '❌ 部分失败'}")
    
    return overall_success


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
