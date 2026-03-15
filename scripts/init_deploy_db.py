#!/usr/bin/env python3
"""
Deploy环境数据库初始化脚本
专门用于初始化deploy环境的生产数据库 doc_cleaning_prod
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.config import settings
from app.models.base import init_database
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def main():
    """初始化deploy环境生产数据库"""
    try:
        # 构建生产数据库URL
        prod_db_url = f"mysql+pymysql://{settings.mysql_user}:{settings.mysql_password}@{settings.mysql_host}:{settings.mysql_port}/doc_cleaning_prod?charset={settings.mysql_charset}"
        
        logger.info("开始初始化Deploy环境生产数据库...")
        logger.info(f"数据库URL: {prod_db_url}")
        logger.info(f"数据库名称: doc_cleaning_prod")
        
        # 初始化数据库
        db_manager = init_database(prod_db_url)
        
        logger.info("Deploy环境生产数据库初始化完成！")
        logger.info("可以启动生产环境服务了: docker-compose -f deploy/docker-compose.yml up -d")
        
        # 测试连接
        session = db_manager.get_session()
        try:
            # 执行简单查询测试连接
            session.execute("SELECT 1")
            logger.info("数据库连接测试成功")
        finally:
            session.close()
            
    except Exception as e:
        logger.error(f"Deploy环境数据库初始化失败: {e}")
        logger.error("请检查:")
        logger.error("1. MySQL服务是否启动: docker-compose -f deploy/docker-compose.yml up -d mysql")
        logger.error("2. 数据库连接配置是否正确")
        logger.error("3. 数据库脚本是否最新: python scripts/generate_init_sql.py")
        sys.exit(1)

if __name__ == "__main__":
    main()
