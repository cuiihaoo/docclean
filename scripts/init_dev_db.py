#!/usr/bin/env python3
"""
Dev环境数据库初始化脚本
专门用于初始化dev环境的开发数据库 doc_cleaning_dev
"""

import sys
import os
import logging

# 添加项目根目录到Python路径
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def main():
    """初始化dev环境开发数据库"""
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger(__name__)

    try:
        from app.config import settings
        from app.models.base import init_database

        # 构建开发数据库URL (注意端口3307)
        dev_db_url = f"mysql+pymysql://{settings.mysql_user}:{settings.mysql_password}@{settings.mysql_host}:3307/doc_cleaning_dev?charset={settings.mysql_charset}"

        logger.info("开始初始化Dev环境开发数据库...")
        logger.info(f"数据库URL: {dev_db_url}")
        logger.info(f"数据库名称: doc_cleaning_dev")
        logger.info(f"数据库端口: 3307")

        # 初始化数据库
        db_manager = init_database(dev_db_url)

        logger.info("Dev环境开发数据库初始化完成！")
        logger.info("可以运行开发环境测试了: python -m pytest tests/")
        logger.info("可以启动开发环境服务了: docker-compose -f dev/docker-compose.yml up -d")

        # 测试连接
        session = db_manager.get_session()
        try:
            # 执行简单查询测试连接
            session.execute("SELECT 1")
            logger.info("数据库连接测试成功")
        finally:
            session.close()

    except Exception as e:
        logger.error(f"Dev环境数据库初始化失败: {e}")
        logger.error("请检查:")
        logger.error("1. MySQL服务是否启动: docker-compose -f dev/docker-compose.yml up -d mysql-dev")
        logger.error("2. 数据库连接配置是否正确")
        logger.error("3. 数据库脚本是否最新: python scripts/generate_init_sql.py")
        sys.exit(1)

if __name__ == "__main__":
    main()
