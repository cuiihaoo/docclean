"""
任务管理服务
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, scoped_session
from sqlalchemy.exc import SQLAlchemyError
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
import uuid

from app.models.task import CleaningTask, WorkModeEnum
from app.constants import TASK_STATUS, STATUS_NAMES
from app.config import settings
from app.core.logger import logger

class TaskManager:
    """任务管理器"""
    
    def __init__(self, database_url: str = None):
        """初始化任务管理器"""
        if database_url is None:
            database_url = settings.database_url
        self.database_url = database_url

        # MySQL数据库引擎参数
        engine_kwargs = {
            'echo': False,
            'pool_size': 10,
            'max_overflow': 20,
            'pool_recycle': 3600,
            'pool_pre_ping': True
        }

        self.engine = create_engine(database_url, **engine_kwargs)
        self.SessionFactory = scoped_session(sessionmaker(bind=self.engine))
        
    def get_session(self):
        """获取数据库会话"""
        return self.SessionFactory()
        
    def close_session(self):
        """关闭会话"""
        self.SessionFactory.remove()

    def create_task(self, task_id: str, filename: str,
                   work_mode: str, enable_cleaning: bool, enable_image_caption: bool = False,
                   timeout_seconds: int = 300, max_retries: int = 3) -> Optional[Dict[str, Any]]:
        """创建新任务"""
        session = self.get_session()
        try:
            # 创建任务对象
            expires_at = datetime.utcnow() + timedelta(hours=24)
            
            # 转换工作模式字符串为枚举
            try:
                # 直接使用字符串值创建枚举，而不是通过名称
                work_mode_enum = WorkModeEnum(work_mode.lower())
            except ValueError:
                raise ValueError(f"无效的工作模式: {work_mode}")

            task = CleaningTask(
                id=task_id,
                filename=filename,
                work_mode=work_mode_enum,
                enable_cleaning=enable_cleaning,
                enable_image_caption=enable_image_caption,
                status=TASK_STATUS['PENDING'],
                timeout_seconds=timeout_seconds,
                max_retries=max_retries,
                expires_at=expires_at
            )

            # 保存到数据库
            session.add(task)
            session.commit()

            logger.info(f"任务创建成功: {task_id}")
            return self.get_task(task_id)

        except SQLAlchemyError as e:
            session.rollback()
            logger.error(f"创建任务失败: {task_id}, 错误: {e}")
            raise e
        finally:
            session.close()

    def get_task(self, task_id: str) -> Optional[Dict[str, Any]]:
        """获取任务信息"""
        session = self.get_session()
        try:
            task = session.query(CleaningTask).filter(CleaningTask.id == task_id).first()

            if task:
                task_dict = task.to_dict()
                task_dict['status_name'] = STATUS_NAMES.get(task.status, 'unknown')
                return task_dict
            return None

        except SQLAlchemyError as e:
            logger.error(f"查询任务失败: {task_id}, 错误: {e}")
            raise e
        finally:
            session.close()

    def update_task_status(self, task_id: str, status: int, **kwargs) -> bool:
        """更新任务状态"""
        session = self.get_session()
        try:
            # 准备更新数据
            update_data = {'status': status}
            update_data.update(kwargs)

            # 更新任务
            updated_rows = session.query(CleaningTask).filter(
                CleaningTask.id == task_id
            ).update(update_data)

            if updated_rows == 0:
                logger.warning(f"任务不存在或更新失败: {task_id}")
                return False

            session.commit()
            logger.info(f"任务状态更新成功: {task_id}, 状态: {status}")
            return True

        except SQLAlchemyError as e:
            session.rollback()
            logger.error(f"更新任务状态失败: {task_id}, 错误: {e}")
            raise e
        finally:
            session.close()



    def list_tasks(self, status: Optional[int] = None, limit: int = 100, offset: int = 0) -> list:
        """列出任务"""
        session = self.get_session()
        try:
            query = session.query(CleaningTask)
            
            if status is not None:
                query = query.filter(CleaningTask.status == status)
                
            tasks = query.order_by(CleaningTask.created_at.desc()).offset(offset).limit(limit).all()
            
            result = []
            for task in tasks:
                task_dict = task.to_dict()
                task_dict['status_name'] = STATUS_NAMES.get(task.status, 'unknown')
                result.append(task_dict)
                
            return result

        except SQLAlchemyError as e:
            logger.error(f"列出任务失败, 错误: {e}")
            raise e
        finally:
            session.close()

    def cleanup_expired_tasks(self, days: int = 7) -> int:
        """清理过期任务"""
        session = self.get_session()
        try:
            cutoff_time = datetime.utcnow() - timedelta(days=days)
            
            # 删除过期任务（级联删除日志）
            deleted_count = session.query(CleaningTask).filter(
                CleaningTask.expires_at < cutoff_time
            ).delete()
            
            session.commit()
            logger.info(f"清理过期任务完成，删除 {deleted_count} 个任务")
            return deleted_count

        except SQLAlchemyError as e:
            session.rollback()
            logger.error(f"清理过期任务失败, 错误: {e}")
            raise e
        finally:
            session.close()
