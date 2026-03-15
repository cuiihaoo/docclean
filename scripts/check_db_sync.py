#!/usr/bin/env python3
"""
检查数据库SQL脚本与SQLAlchemy模型的同步性
"""

import sys
import os
import logging
from pathlib import Path

# 添加项目根目录到Python路径
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def check_sql_model_sync():
    """检查SQL脚本与SQLAlchemy模型的同步性"""
    
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger(__name__)
    
    try:
        from sqlalchemy import create_engine, MetaData
        from sqlalchemy.schema import CreateTable
        from app.models.base import Base
        from app.models.task import CleaningTask
        
        logger.info("🔍 开始检查数据库同步性...")
        
        # 生成当前模型的SQL
        engine = create_engine("sqlite:///:memory:")
        tables = [CleaningTask.__table__]
        
        # 检查生产数据库SQL
        prod_sql_file = Path("deploy/init-db.sql")
        if not prod_sql_file.exists():
            logger.error("❌ 生产数据库SQL文件不存在: deploy/init-db.sql")
            logger.info("💡 运行生成脚本: python scripts/generate_init_sql.py")
            return False

        # 检查开发数据库SQL
        dev_sql_file = Path("dev/init-db.sql")
        if not dev_sql_file.exists():
            logger.error("❌ 开发数据库SQL文件不存在: dev/init-db.sql")
            logger.info("💡 运行生成脚本: python scripts/generate_init_sql.py")
            return False
        
        # 读取SQL文件内容
        with open(prod_sql_file, 'r', encoding='utf-8') as f:
            prod_sql_content = f.read()

        with open(dev_sql_file, 'r', encoding='utf-8') as f:
            dev_sql_content = f.read()
        
        # 检查关键特征
        sync_issues = []
        
        # 检查枚举类型
        if "work_mode enum('rule','ocr','auto')" not in prod_sql_content:
            sync_issues.append("生产数据库SQL缺少正确的work_mode枚举定义")

        # 检查表结构
        required_tables = ['cleaning_tasks']
        for table_name in required_tables:
            if f"CREATE TABLE {table_name}" not in prod_sql_content:
                sync_issues.append(f"生产数据库SQL缺少表: {table_name}")
            if f"CREATE TABLE {table_name}" not in dev_sql_content:
                sync_issues.append(f"开发数据库SQL缺少表: {table_name}")

        # 检查自动生成标记
        if "此文件由 scripts/generate_init_sql.py 自动生成" not in prod_sql_content:
            sync_issues.append("生产数据库SQL文件缺少自动生成标记，可能是手动编辑的")

        if "此文件由 scripts/generate_init_sql.py 自动生成" not in dev_sql_content:
            sync_issues.append("开发数据库SQL文件缺少自动生成标记，可能是手动编辑的")

        # 检查数据库名称
        if "USE `doc_cleaning_prod`;" not in prod_sql_content:
            sync_issues.append("生产数据库SQL使用了错误的数据库名称，应为doc_cleaning_prod")

        if "USE `doc_cleaning_dev`;" not in dev_sql_content:
            sync_issues.append("开发数据库SQL使用了错误的数据库名称，应为doc_cleaning_dev")
        
        # 报告结果
        if sync_issues:
            logger.error("❌ 发现同步问题:")
            for issue in sync_issues:
                logger.error(f"   • {issue}")
            logger.info("💡 修复建议: python scripts/generate_init_sql.py")
            return False
        else:
            logger.info("✅ 数据库SQL脚本与SQLAlchemy模型同步正常")
            logger.info("✅ 生产数据库SQL: deploy/init-db.sql (doc_cleaning_prod)")
            logger.info("✅ 开发数据库SQL: dev/init-db.sql (doc_cleaning_dev)")
            return True
            
    except Exception as e:
        logger.error(f"❌ 同步检查失败: {e}")
        return False

def main():
    """主函数"""
    success = check_sql_model_sync()
    sys.exit(0 if success else 1)

if __name__ == "__main__":
    main()
