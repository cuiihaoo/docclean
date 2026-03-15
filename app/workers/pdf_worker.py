"""
PDF处理进程池模块
解决PyMuPDF并发问题，通过独立进程处理PDF文件
"""
import os
import sys
import time
import tempfile
import traceback
import multiprocessing as mp
from pathlib import Path
from typing import Dict, Any, Optional
from datetime import datetime

# 添加项目根目录到Python路径
sys.path.insert(0, '/data/doc_cleaning')

from app.core.logger import logger


def _worker_init():
    """工作进程初始化函数"""
    try:
        # 预热PyMuPDF和相关库，避免首次调用开销
        import pymupdf
        import pdfplumber
        
        # 设置进程名称便于调试
        current_process = mp.current_process()
        logger.info(f"PDF工作进程初始化完成: {current_process.name} (PID: {os.getpid()})")
        
    except Exception as e:
        logger.error(f"PDF工作进程初始化失败: {e}")
        raise


def process_pdf_in_isolated_process(file_path: str, work_mode: str, enable_cleaning: bool, output_dir: str, task_id: str = None, enable_image_caption: bool = False) -> Dict[str, Any]:
    """
    在独立进程中处理文档文件（支持所有格式）

    Args:
        file_path: 文档文件路径（PDF、OFD、DOC等）
        work_mode: 工作模式 (rule/ocr/auto)
        enable_cleaning: 是否启用清理
        output_dir: 输出目录
        task_id: 任务ID，用于图片处理
        enable_image_caption: 是否启用图片描述功能

    Returns:
        处理结果字典
    """
    process_start_time = time.time()
    current_process = mp.current_process()
    
    logger.info(f"开始处理文档文件: {file_path} (进程: {current_process.name}, PID: {os.getpid()})")
    
    try:
        # 验证输入参数
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"文档文件不存在: {file_path}")

        if not os.path.exists(output_dir):
            os.makedirs(output_dir, exist_ok=True)
        
        # 在独立进程中创建cleaner，避免全局状态污染
        from app.doc_cleaner.doc_cleaner import create_doc_cleaner
        from app.config import settings

        cleaner_settings = {
            'work_mode': work_mode,
            'enable_cleaning': enable_cleaning,
            'libreoffice_bin': settings.libreoffice_bin,
            'image_location': settings.image_location,
            'remove_formula': settings.remove_formula
        }
        
        logger.info(f"创建文档清理器: {cleaner_settings}")
        cleaner = create_doc_cleaner(file_path, **cleaner_settings)
        
        # 执行文档清理
        logger.info("开始执行文档清理...")
        clean_start_time = time.time()
        cleaner.clean()
        clean_duration = time.time() - clean_start_time
        
        # 导出结果
        logger.info("开始导出处理结果...")
        export_start_time = time.time()

        # 先保存图片到本地，确保图片文件存在后再进行图片处理
        cleaner.save_image(output_dir=output_dir)
        cleaner.export_to_md(output_dir=output_dir)
        # 最后导出JSON并进行图片处理（此时图片已经保存到本地）
        cleaner.export_to_json(output_dir=output_dir, task_id=task_id, enable_image_caption=enable_image_caption)

        export_duration = time.time() - export_start_time
        total_duration = time.time() - process_start_time
        
        # 获取处理统计信息
        pages_processed = len(cleaner.pages) if hasattr(cleaner, 'pages') else 0
        
        result = {
            'status': 'success',
            'output_dir': output_dir,
            'pages_processed': pages_processed,
            'processing_time': {
                'clean_duration': round(clean_duration, 2),
                'export_duration': round(export_duration, 2),
                'total_duration': round(total_duration, 2)
            },
            'process_info': {
                'process_name': current_process.name,
                'process_id': os.getpid(),
                'completed_at': datetime.now().isoformat()
            }
        }
        
        logger.info(f"文档处理完成: {file_path}, 耗时: {total_duration:.2f}s, 页数: {pages_processed}")
        return result

    except Exception as e:
        error_msg = f"文档处理失败: {file_path}, 错误: {str(e)}"
        logger.error(f"{error_msg}\n{traceback.format_exc()}")
        
        return {
            'status': 'error',
            'error': str(e),
            'error_type': type(e).__name__,
            'traceback': traceback.format_exc(),
            'process_info': {
                'process_name': current_process.name,
                'process_id': os.getpid(),
                'failed_at': datetime.now().isoformat()
            }
        }
        
    finally:
        # 确保资源清理
        try:
            if 'cleaner' in locals():
                cleaner.close_document()
                logger.debug("文档资源清理完成")
        except Exception as cleanup_error:
            logger.warning(f"资源清理时出现警告: {cleanup_error}")


class PDFProcessorPool:
    """文档处理进程池管理器（支持PDF、OFD、DOC等所有格式）"""
    
    def __init__(self, max_workers: int = 2, maxtasksperchild: int = 20):
        """
        初始化文档处理进程池

        Args:
            max_workers: 最大工作进程数
            maxtasksperchild: 每个进程处理的最大任务数，超过后重启进程
        """
        self.max_workers = max_workers
        self.maxtasksperchild = maxtasksperchild
        self.pool = None
        self._initialize_pool()
        
    def _initialize_pool(self):
        """初始化进程池"""
        try:
            self.pool = mp.Pool(
                processes=self.max_workers,
                initializer=_worker_init,
                maxtasksperchild=self.maxtasksperchild
            )
            logger.info(f"PDF进程池初始化完成: {self.max_workers} 个工作进程, 每进程最大任务数: {self.maxtasksperchild}")
            
        except Exception as e:
            logger.error(f"PDF进程池初始化失败: {e}")
            raise
    
    def submit_task(self, file_path: str, work_mode: str, enable_cleaning: bool, output_dir: str, timeout: int = 300, task_id: str = None, enable_image_caption: bool = False):
        """
        提交文档处理任务到进程池

        Args:
            file_path: 文档文件路径（支持PDF、OFD、DOC等）
            work_mode: 工作模式
            enable_cleaning: 是否启用清理
            output_dir: 输出目录
            timeout: 超时时间（秒）
            task_id: 任务ID，用于图片处理
            enable_image_caption: 是否启用图片描述功能

        Returns:
            处理结果
        """
        if not self.pool:
            raise RuntimeError("进程池未初始化")

        # 验证输入参数
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"文档文件不存在: {file_path}")

        logger.info(f"提交文档处理任务: {file_path}")

        async_result = None
        try:
            # 异步提交任务
            async_result = self.pool.apply_async(
                process_pdf_in_isolated_process,
                args=(file_path, work_mode, enable_cleaning, output_dir, task_id, enable_image_caption),
                error_callback=self._task_error_callback
            )

            # 等待结果，支持超时
            result = async_result.get(timeout=timeout)

            if result['status'] == 'error':
                error_msg = f"文档处理失败: {result['error']}"
                if 'error_type' in result:
                    error_msg += f" (类型: {result['error_type']})"
                raise Exception(error_msg)

            logger.info(f"文档处理任务完成: {file_path}")
            return result

        except mp.TimeoutError:
            error_msg = f"文档处理超时: {file_path} (超时时间: {timeout}s)"
            logger.error(error_msg)

            # 尝试终止超时的任务
            if async_result:
                try:
                    async_result._terminate()
                except:
                    pass

            raise Exception(f"文档处理超时，超过 {timeout} 秒")

        except Exception as e:
            logger.error(f"提交文档处理任务失败: {file_path}, 错误: {e}")
            raise

    def _task_error_callback(self, error):
        """任务错误回调函数"""
        logger.error(f"PDF处理任务异步错误: {error}")

    def get_pool_status(self) -> Dict[str, Any]:
        """获取进程池状态信息"""
        if not self.pool:
            return {'status': 'not_initialized'}

        try:
            # 获取进程池基本信息
            return {
                'status': 'running',
                'max_workers': self.max_workers,
                'maxtasksperchild': self.maxtasksperchild,
                'pool_alive': self.is_alive()
            }
        except Exception as e:
            return {
                'status': 'error',
                'error': str(e)
            }
    
    def shutdown(self, timeout: int = 30):
        """
        关闭进程池

        Args:
            timeout: 等待进程结束的超时时间
        """
        if not self.pool:
            logger.info("PDF进程池已经关闭或未初始化")
            return

        logger.info("开始关闭PDF进程池...")
        shutdown_start_time = time.time()

        try:
            # 不再接受新任务
            logger.info("停止接受新任务...")
            self.pool.close()

            # 使用超时等待所有任务完成
            logger.info(f"等待所有任务完成 (超时: {timeout}s)...")

            # 创建一个线程来执行join，以便支持超时
            import threading
            join_thread = threading.Thread(target=self.pool.join)
            join_thread.start()
            join_thread.join(timeout=timeout)

            if join_thread.is_alive():
                logger.warning(f"等待任务完成超时 ({timeout}s)，强制终止进程池")
                self.pool.terminate()
                self.pool.join()  # 等待强制终止完成
            else:
                logger.info("所有任务正常完成")

        except Exception as e:
            logger.error(f"关闭PDF进程池时出错: {e}")
            try:
                # 强制终止
                logger.info("执行强制终止...")
                self.pool.terminate()
                self.pool.join()
            except Exception as terminate_error:
                logger.error(f"强制终止进程池失败: {terminate_error}")

        finally:
            self.pool = None
            shutdown_duration = time.time() - shutdown_start_time
            logger.info(f"PDF进程池关闭完成，耗时: {shutdown_duration:.2f}s")
    
    def is_alive(self) -> bool:
        """检查进程池是否正常运行"""
        return self.pool is not None

    def restart_pool(self):
        """重启进程池"""
        logger.info("重启PDF进程池...")

        try:
            # 关闭现有进程池
            if self.pool:
                self.shutdown(timeout=10)

            # 重新初始化
            self._initialize_pool()
            logger.info("PDF进程池重启完成")

        except Exception as e:
            logger.error(f"重启PDF进程池失败: {e}")
            raise

    def health_check(self) -> Dict[str, Any]:
        """健康检查"""
        try:
            if not self.pool:
                return {
                    'status': 'unhealthy',
                    'reason': 'pool_not_initialized',
                    'timestamp': datetime.now().isoformat()
                }

            # 简单的健康检查：提交一个轻量级任务
            test_start_time = time.time()

            # 创建一个临时测试函数
            def health_check_task():
                return {'status': 'ok', 'pid': os.getpid()}

            async_result = self.pool.apply_async(health_check_task)
            result = async_result.get(timeout=5)  # 5秒超时

            health_check_duration = time.time() - test_start_time

            return {
                'status': 'healthy',
                'response_time': health_check_duration,
                'worker_pid': result.get('pid'),
                'timestamp': datetime.now().isoformat()
            }

        except Exception as e:
            return {
                'status': 'unhealthy',
                'reason': str(e),
                'error_type': type(e).__name__,
                'timestamp': datetime.now().isoformat()
            }
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.shutdown()


# 全局进程池实例（单例模式）
_global_pdf_pool: Optional[PDFProcessorPool] = None


def get_pdf_processor_pool(max_workers: int = 2, maxtasksperchild: int = 20) -> PDFProcessorPool:
    """
    获取全局PDF处理进程池实例（单例模式）
    
    Args:
        max_workers: 最大工作进程数
        maxtasksperchild: 每个进程处理的最大任务数
        
    Returns:
        PDF处理进程池实例
    """
    global _global_pdf_pool
    
    if _global_pdf_pool is None or not _global_pdf_pool.is_alive():
        logger.info("创建新的PDF处理进程池")
        _global_pdf_pool = PDFProcessorPool(max_workers=max_workers, maxtasksperchild=maxtasksperchild)
    
    return _global_pdf_pool


def shutdown_global_pdf_pool():
    """关闭全局PDF处理进程池"""
    global _global_pdf_pool

    if _global_pdf_pool:
        _global_pdf_pool.shutdown()
        _global_pdf_pool = None
        logger.info("全局PDF处理进程池已关闭")


# 信号处理器，确保优雅关闭
import signal
import atexit

def _signal_handler(signum, frame):
    """信号处理器，优雅关闭进程池"""
    logger.info(f"接收到信号 {signum}，开始关闭PDF进程池...")
    shutdown_global_pdf_pool()

def _register_signal_handlers():
    """注册信号处理器"""
    try:
        signal.signal(signal.SIGTERM, _signal_handler)
        signal.signal(signal.SIGINT, _signal_handler)
        atexit.register(shutdown_global_pdf_pool)
        logger.debug("PDF进程池信号处理器注册完成")
    except Exception as e:
        logger.warning(f"注册信号处理器失败: {e}")

# 自动注册信号处理器
_register_signal_handlers()
