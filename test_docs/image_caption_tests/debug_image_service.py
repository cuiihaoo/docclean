#!/usr/bin/env python3
"""
调试图片处理服务
"""

import sys
import json
from pathlib import Path

# 添加项目根目录到Python路径
sys.path.insert(0, '/data/doc_cleaning')

def test_image_service_creation():
    """测试图片处理服务创建"""
    print("🔧 测试图片处理服务创建...")
    
    try:
        from app.services.image_processing_service import create_image_processing_service
        
        print("正在创建图片处理服务...")
        image_service = create_image_processing_service()
        
        if image_service:
            print("✅ 图片处理服务创建成功")
            return image_service
        else:
            print("❌ 图片处理服务创建失败")
            return None
            
    except Exception as e:
        print(f"❌ 图片处理服务创建异常: {e}")
        import traceback
        traceback.print_exc()
        return None

def test_image_processing():
    """测试图片处理流程"""
    print("\n🔧 测试图片处理流程...")
    
    # 创建服务
    image_service = test_image_service_creation()
    if not image_service:
        return False
    
    # 创建测试JSON数据
    test_json_data = {
        "data_type": "pdf",
        "id": 1942771966356365300,
        "title": "test_document",
        "content": [
            {
                "section_id": 1,
                "section_title": "测试章节",
                "section_content": "包含图片的测试内容：<img src=\"image/91.png\">待替换的图片描述</img>",
                "title_level": 1,
                "page_num": [0],
                "text_bbox": [[50, 100, 500, 200]],
                "related_images": ["91.png", "92.png"]
            }
        ]
    }
    
    try:
        print("开始处理图片...")
        task_id = "debug_test_task"

        # 创建临时输出目录和图片
        import tempfile
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            image_dir = temp_path / "image"
            image_dir.mkdir(exist_ok=True)

            # 创建测试图片文件
            (image_dir / "91.png").write_bytes(b"fake image content for testing")
            (image_dir / "92.png").write_bytes(b"fake image content for testing")

            print(f"创建临时目录: {temp_path}")
            print(f"创建测试图片: {list(image_dir.iterdir())}")

            # 传递输出目录
            processed_data = image_service.process_document_images(test_json_data, task_id, str(temp_path))
        
        print("✅ 图片处理完成")
        print(f"处理结果: {len(processed_data.get('content', []))} 个内容项")
        
        return True
        
    except Exception as e:
        print(f"❌ 图片处理异常: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_config():
    """测试配置"""
    print("\n⚙️ 测试配置...")
    
    try:
        from app.config import settings
        
        config_items = [
            ("VLM_API_URL", settings.vlm_api_url),
            ("VLM_API_KEY", settings.vlm_api_key[:20] + "..." if settings.vlm_api_key else ""),
            ("VLM_MODEL_CODE", settings.vlm_model_code),
            ("OSS_ENDPOINT", settings.oss_endpoint),
            ("OSS_BUCKET_NAME", settings.oss_bucket_name),
            ("OSS_BID", settings.oss_bid),
        ]
        
        print("配置项检查:")
        all_configured = True
        for name, value in config_items:
            if value:
                print(f"✅ {name}: {value}")
            else:
                print(f"❌ {name}: 未配置")
                all_configured = False
        
        return all_configured
        
    except Exception as e:
        print(f"❌ 配置检查异常: {e}")
        return False

def main():
    """主函数"""
    print("🚀 图片处理服务调试")
    print("=" * 60)
    
    # 测试配置
    config_ok = test_config()
    
    # 测试服务创建
    service_ok = test_image_service_creation() is not None
    
    # 测试图片处理
    processing_ok = False
    if service_ok:
        processing_ok = test_image_processing()
    
    print("\n" + "=" * 60)
    print("📊 测试结果:")
    print(f"   配置检查: {'✅ 通过' if config_ok else '❌ 失败'}")
    print(f"   服务创建: {'✅ 通过' if service_ok else '❌ 失败'}")
    print(f"   图片处理: {'✅ 通过' if processing_ok else '❌ 失败'}")
    
    overall_success = config_ok and service_ok and processing_ok
    print(f"\n🎯 总体结果: {'✅ 全部通过' if overall_success else '❌ 部分失败'}")
    
    return overall_success

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
