"""
数据库基础配置和初始化
"""

from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, scoped_session
from sqlalchemy.pool import QueuePool

from app.core.logger import logger

# 创建基础模型类
Base = declarative_base()

class DatabaseManager:
    """数据库管理器"""
    
    def __init__(self, database_url: str):
        self.database_url = database_url
        self.engine = None
        self.SessionFactory = None
        
    def init_engine(self):
        """初始化数据库引擎"""
        self.engine = create_engine(
            self.database_url,
            poolclass=QueuePool,
            pool_size=10,
            max_overflow=20,
            pool_recycle=3600,
            pool_pre_ping=True,
            echo=False  # 生产环境设为False
        )
        
        # 创建会话工厂
        self.SessionFactory = scoped_session(
            sessionmaker(bind=self.engine, expire_on_commit=False)
        )
        
        logger.info(f"数据库引擎初始化完成: {self.database_url}")
        
    def create_tables(self):
        """创建所有表"""
        if not self.engine:
            raise RuntimeError("数据库引擎未初始化")
            
        Base.metadata.create_all(self.engine)
        logger.info("数据库表创建完成")
        
    def get_session(self):
        """获取数据库会话"""
        if not self.SessionFactory:
            raise RuntimeError("数据库会话工厂未初始化")
        return self.SessionFactory()
        
    def close_session(self):
        """关闭会话"""
        if self.SessionFactory:
            self.SessionFactory.remove()

# 全局数据库管理器实例
db_manager = None

def init_database(database_url: str) -> DatabaseManager:
    """初始化数据库"""
    global db_manager
    
    db_manager = DatabaseManager(database_url)
    db_manager.init_engine()
    db_manager.create_tables()
    
    return db_manager

def get_db_session():
    """获取数据库会话的便捷函数"""
    if not db_manager:
        raise RuntimeError("数据库未初始化，请先调用 init_database()")
    return db_manager.get_session()
