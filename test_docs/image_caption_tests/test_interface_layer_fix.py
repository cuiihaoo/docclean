#!/usr/bin/env python3
"""
测试接口层修改
验证enable_image_caption参数在整个接口层的正确处理
"""

import sys
import tempfile
import json
from pathlib import Path

# 添加项目根目录到Python路径
sys.path.insert(0, '/data/doc_cleaning')


def test_task_manager():
    """测试任务管理器的enable_image_caption支持"""
    print("🔧 测试任务管理器...")
    
    try:
        from app.services.task_manager import TaskManager
        from app.config import settings
        
        # 创建任务管理器
        task_manager = TaskManager()
        
        # 测试创建任务（包含enable_image_caption参数）
        test_task_id = "test_interface_task_123"
        
        try:
            task = task_manager.create_task(
                task_id=test_task_id,
                filename="test_document.pdf",
                work_mode="rule",
                enable_cleaning=False,
                enable_image_caption=True,  # 测试新参数
                timeout_seconds=300,
                max_retries=3
            )
            
            if task and 'enable_image_caption' in task:
                print(f"✅ 任务创建成功，enable_image_caption: {task['enable_image_caption']}")
                
                # 测试获取任务
                retrieved_task = task_manager.get_task(test_task_id)
                if retrieved_task and retrieved_task.get('enable_image_caption') == True:
                    print("✅ 任务获取成功，enable_image_caption字段正确")
                else:
                    print("❌ 任务获取失败或字段不正确")
                    return False
            else:
                print("❌ 任务创建失败或缺少enable_image_caption字段")
                return False
                
        except Exception as e:
            if "Unknown column 'enable_image_caption'" in str(e):
                print("❌ 数据库缺少enable_image_caption字段，需要执行数据库迁移")
                print("💡 请执行: mysql -u root -p < migrations/add_enable_image_caption_column.sql")
                return False
            else:
                print(f"❌ 任务管理器测试失败: {e}")
                return False
        
        return True
        
    except Exception as e:
        print(f"❌ 任务管理器测试异常: {e}")
        return False


def test_task_schema():
    """测试任务响应模型"""
    print("\n📋 测试任务响应模型...")
    
    try:
        from app.schemas.task import TaskStatusResponse
        
        # 测试模型是否包含enable_image_caption字段
        test_data = {
            "task_id": "test_123",
            "status": 2,
            "status_name": "completed",
            "progress": 100,
            "filename": "test.pdf",
            "work_mode": "rule",
            "enable_cleaning": False,
            "enable_image_caption": True,  # 测试新字段
            "created_at": "2025-07-28T16:00:00"
        }
        
        try:
            response = TaskStatusResponse(**test_data)
            if hasattr(response, 'enable_image_caption') and response.enable_image_caption == True:
                print("✅ TaskStatusResponse模型支持enable_image_caption字段")
                return True
            else:
                print("❌ TaskStatusResponse模型缺少enable_image_caption字段")
                return False
        except Exception as e:
            print(f"❌ TaskStatusResponse模型测试失败: {e}")
            return False
        
    except Exception as e:
        print(f"❌ 任务响应模型测试异常: {e}")
        return False


def test_api_interface():
    """测试API接口参数"""
    print("\n🌐 测试API接口参数...")
    
    try:
        # 检查异步API
        from app.api.async_endpoints import submit_task
        import inspect
        
        sig = inspect.signature(submit_task)
        params = list(sig.parameters.keys())
        
        if 'enable_image_caption' in params:
            print("✅ 异步API包含enable_image_caption参数")
        else:
            print("❌ 异步API缺少enable_image_caption参数")
            return False
        
        # 检查同步API
        from app.api.sync_endpoints import sync_process_file
        
        sig = inspect.signature(sync_process_file)
        params = list(sig.parameters.keys())
        
        if 'enable_image_caption' in params:
            print("✅ 同步API包含enable_image_caption参数")
        else:
            print("❌ 同步API缺少enable_image_caption参数")
            return False
        
        return True
        
    except Exception as e:
        print(f"❌ API接口测试异常: {e}")
        return False


def test_database_model():
    """测试数据库模型"""
    print("\n🗄️ 测试数据库模型...")
    
    try:
        from app.models.task import CleaningTask
        
        # 检查模型是否包含enable_image_caption字段
        if hasattr(CleaningTask, 'enable_image_caption'):
            print("✅ CleaningTask模型包含enable_image_caption字段")
            
            # 检查字段属性
            column = CleaningTask.enable_image_caption
            if hasattr(column.property, 'columns'):
                col = column.property.columns[0]
                print(f"   字段类型: {col.type}")
                print(f"   默认值: {col.default}")
                print(f"   可空: {col.nullable}")
                print(f"   注释: {col.comment}")
            
            return True
        else:
            print("❌ CleaningTask模型缺少enable_image_caption字段")
            return False
        
    except Exception as e:
        print(f"❌ 数据库模型测试异常: {e}")
        return False


def main():
    """主函数"""
    print("🚀 接口层修改验证测试")
    print("=" * 60)
    
    # 测试数据库模型
    model_ok = test_database_model()
    
    # 测试任务响应模型
    schema_ok = test_task_schema()
    
    # 测试API接口
    api_ok = test_api_interface()
    
    # 测试任务管理器（可能需要数据库迁移）
    task_manager_ok = test_task_manager()
    
    print("\n" + "=" * 60)
    print("📊 测试结果:")
    print(f"   数据库模型: {'✅ 通过' if model_ok else '❌ 失败'}")
    print(f"   响应模型: {'✅ 通过' if schema_ok else '❌ 失败'}")
    print(f"   API接口: {'✅ 通过' if api_ok else '❌ 失败'}")
    print(f"   任务管理器: {'✅ 通过' if task_manager_ok else '❌ 失败'}")
    
    overall_success = model_ok and schema_ok and api_ok and task_manager_ok
    print(f"\n🎯 总体结果: {'✅ 全部通过' if overall_success else '❌ 部分失败'}")
    
    if overall_success:
        print("\n🎉 接口层修改验证成功！")
        print("💡 所有组件都正确支持enable_image_caption参数")
    else:
        print("\n💡 问题排查建议:")
        if not task_manager_ok:
            print("   - 执行数据库迁移: mysql -u root -p < migrations/add_enable_image_caption_column.sql")
        if not model_ok:
            print("   - 检查数据库模型定义")
        if not schema_ok:
            print("   - 检查响应模型定义")
        if not api_ok:
            print("   - 检查API接口参数定义")
    
    return overall_success


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
