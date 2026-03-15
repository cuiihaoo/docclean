#!/usr/bin/env python3
"""
自动生成数据库初始化SQL脚本
基于SQLAlchemy模型生成与模型完全一致的SQL脚本
"""

import sys
import os
import logging
from pathlib import Path

# 添加项目根目录到Python路径
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def generate_sql_script(database_name: str, output_file: str):
    """生成数据库初始化SQL脚本"""
    
    from sqlalchemy import create_engine, MetaData
    from sqlalchemy.schema import CreateTable, CreateIndex
    from app.models.base import Base
    from app.models.task import CleaningTask
    
    logger = logging.getLogger(__name__)
    
    # 创建内存中的SQLite引擎用于生成SQL（不实际连接数据库）
    engine = create_engine("sqlite:///:memory:")
    
    # 生成SQL语句
    sql_statements = []
    
    # 添加文件头注释
    sql_statements.append(f"-- {database_name}数据库初始化脚本")
    sql_statements.append("-- 此文件由 scripts/generate_init_sql.py 自动生成，请勿手动编辑")
    sql_statements.append("")
    sql_statements.append("-- 设置字符集")
    sql_statements.append("SET NAMES utf8mb4;")
    sql_statements.append("SET FOREIGN_KEY_CHECKS = 0;")
    sql_statements.append("")
    
    # 创建数据库
    sql_statements.append(f"-- 创建数据库（如果不存在）")
    sql_statements.append(f"CREATE DATABASE IF NOT EXISTS `{database_name}` DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;")
    sql_statements.append(f"USE `{database_name}`;")
    sql_statements.append("")
    
    # 获取所有表的创建语句
    tables = [CleaningTask.__table__]
    
    for table in tables:
        # 生成DROP TABLE语句
        sql_statements.append(f"-- {table.comment or table.name}")
        sql_statements.append(f"DROP TABLE IF EXISTS `{table.name}`;")
        
        # 生成CREATE TABLE语句
        create_table = CreateTable(table)
        create_sql = str(create_table.compile(engine, compile_kwargs={"literal_binds": True}))

        # 转换为MySQL语法
        create_sql = convert_to_mysql_syntax(create_sql, table)

        # 确保CREATE TABLE语句以分号结尾
        if not create_sql.rstrip().endswith(';'):
            create_sql = create_sql.rstrip() + ';'

        sql_statements.append(create_sql)
        sql_statements.append("")

        # 生成索引语句
        for index in table.indexes:
            create_index = CreateIndex(index)
            index_sql = str(create_index.compile(engine))
            sql_statements.append(f"-- 创建索引: {index.name}")
            sql_statements.append(index_sql + ";")
            sql_statements.append("")

    # 重新启用外键检查
    sql_statements.append("SET FOREIGN_KEY_CHECKS = 1;")
    sql_statements.append("")
    
    # 写入文件
    output_path = Path(output_file)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(sql_statements))
    
    logger.info(f"✅ SQL脚本生成完成: {output_file}")
    return output_file

def convert_to_mysql_syntax(create_sql: str, table) -> str:
    """将SQLAlchemy生成的SQL转换为MySQL语法"""

    # 基本的SQLite到MySQL的转换
    mysql_sql = create_sql

    # 处理枚举类型 - 在转换数据类型之前先处理
    import re

    if "work_mode" in mysql_sql:
        mysql_sql = re.sub(
            r'work_mode VARCHAR\(\d+\)(\s+NOT NULL)?',
            r"work_mode enum('rule','ocr','auto')\1",
            mysql_sql
        )



    # 替换数据类型
    mysql_sql = mysql_sql.replace("INTEGER", "int")
    mysql_sql = mysql_sql.replace("BIGINT", "bigint")
    mysql_sql = mysql_sql.replace("SMALLINT", "smallint")
    mysql_sql = mysql_sql.replace("VARCHAR", "varchar")
    mysql_sql = mysql_sql.replace("TEXT", "text")
    mysql_sql = mysql_sql.replace("DATETIME", "datetime")
    mysql_sql = mysql_sql.replace("BOOLEAN", "tinyint(1)")
    mysql_sql = mysql_sql.replace("JSON", "json")

    # 处理默认值
    mysql_sql = mysql_sql.replace("DEFAULT 0", "DEFAULT '0'")
    mysql_sql = mysql_sql.replace("DEFAULT 1", "DEFAULT '1'")
    mysql_sql = mysql_sql.replace("DEFAULT (CURRENT_TIMESTAMP)", "DEFAULT CURRENT_TIMESTAMP")



    # 添加注释
    mysql_sql = add_column_comments(mysql_sql, table)

    # 添加引擎和字符集
    table_comment = table.comment or table.name
    mysql_sql += f" ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='{table_comment}'"

    return mysql_sql

def add_column_comments(mysql_sql: str, table) -> str:
    """添加列注释"""
    import re

    # 为每个列添加注释
    for column in table.columns:
        if column.comment:
            # 查找列定义并添加注释
            pattern = rf'`{column.name}`\s+[^,\)]+(?=,|\))'

            def add_comment(match):
                column_def = match.group(0)
                if 'COMMENT' not in column_def:
                    return f"{column_def} COMMENT '{column.comment}'"
                return column_def

            mysql_sql = re.sub(pattern, add_comment, mysql_sql)

    return mysql_sql

def main():
    """主函数"""
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger(__name__)

    try:
        # 生成数据库SQL脚本
        logger.info("🚀 开始生成数据库初始化SQL脚本...")

        # 生产数据库 (deploy环境)
        prod_sql = generate_sql_script("doc_cleaning_prod", "deploy/init-db.sql")
        logger.info(f"✅ 生产数据库SQL: {prod_sql}")

        # 开发数据库 (dev环境)
        dev_sql = generate_sql_script("doc_cleaning_dev", "dev/init-db.sql")
        logger.info(f"✅ 开发数据库SQL: {dev_sql}")

        logger.info("🎉 所有SQL脚本生成完成！")
        logger.info("💡 提示: 这些文件已自动生成，请勿手动编辑")
        logger.info("📁 生产环境: deploy/init-db.sql (doc_cleaning_prod)")
        logger.info("📁 开发环境: dev/init-db.sql (doc_cleaning_dev)")

    except Exception as e:
        logger.error(f"❌ 生成SQL脚本失败: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
