#!/usr/bin/env python3
"""
异步文件清洗接口压力测试脚本

这是一个专为异步接口设计的压力测试工具，融合了同步测试脚本的优秀特性。

快速开始:
  python test_docs/async_pressure_test.py                           # 使用默认配置
  python test_docs/async_pressure_test.py --concurrent 10          # 10个并发任务
  python test_docs/async_pressure_test.py --mode auto              # 测试auto模式
  python test_docs/async_pressure_test.py --enable-cleaning        # 启用清洗模式
  python test_docs/async_pressure_test.py --process-count 16       # 设置进程池进程数
  python test_docs/async_pressure_test.py --help                   # 查看所有选项

主要功能:
1. 支持并发任务提交和管理
2. 智能状态轮询和进度监控
3. 详细的性能统计和分析
4. 完整的异步任务生命周期测试
5. 实时日志记录和会话管理
6. 错误处理和重试机制

压力测试特性:
- 并发任务提交
- 实时进度监控
- 性能瓶颈分析
- 资源使用统计
- 错误分类统计
"""

import asyncio
import aiohttp
import time
import json
import threading
from pathlib import Path
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, asdict
from typing import Dict, List, Optional, Tuple
import argparse
import sys
import os
from collections import defaultdict

# 测试配置
BASE_URL = "http://127.0.0.1:8001"
TEST_DATA_DIR = "/data/doc_cleaning/dev-data/test_paper"
OUTPUT_DIR = "/data/doc_cleaning/test_results"

# 压力测试配置
CONCURRENT_TASKS = 10        # 默认并发任务数
MAX_TEST_FILES = 1         # 最大测试文件数
POLL_INTERVAL = 1           # 状态轮询间隔(秒)
TASK_TIMEOUT = 120          # 单任务超时时间(秒)
MAX_RETRIES = 1             # 最大重试次数

# 工作模式配置
WORK_MODE = "rule"          # rule/ocr/auto
ENABLE_CLEANING = False     # 清洗模式
ENABLE_IMAGE_CAPTION = True # 图片描述功能

# 进程池配置
DEFAULT_PROCESS_COUNT = 4   # 默认进程数

@dataclass
class TaskResult:
    """任务结果数据类"""
    task_id: str
    file_name: str
    file_size_kb: float
    work_mode: str
    enable_cleaning: bool
    enable_image_caption: bool
    
    # 时间统计
    submit_time: float = 0.0
    processing_time: float = 0.0
    download_time: float = 0.0
    total_time: float = 0.0
    
    # 状态信息
    success: bool = False
    status_name: str = "unknown"
    progress: int = 0
    retry_count: int = 0
    
    # 错误信息
    error_message: Optional[str] = None
    error_code: Optional[str] = None
    
    # 响应信息
    response_size_kb: float = 0.0
    output_file: Optional[str] = None
    
    # 时间戳
    created_at: str = ""
    started_at: Optional[str] = None
    completed_at: Optional[str] = None

class TestLogger:
    """日志记录器（复用同步脚本的实现）"""
    def __init__(self, log_file_path):
        self.log_file_path = log_file_path
        self.log_file = open(log_file_path, 'w', encoding='utf-8')
        self._lock = threading.Lock()

    def print_and_log(self, message, end='\n'):
        """线程安全的日志输出"""
        with self._lock:
            print(message, end=end)
            self.log_file.write(message + end)
            self.log_file.flush()

    def close(self):
        """关闭日志文件"""
        if self.log_file:
            self.log_file.close()

class AsyncTaskManager:
    """异步任务管理器"""
    
    def __init__(self, base_url: str, logger: TestLogger, concurrent_tasks: int = 5, zip_dir_path: str = None):
        self.base_url = base_url
        self.logger = logger
        self.concurrent_tasks = concurrent_tasks
        self.zip_dir_path = zip_dir_path
        self.session = None
        self.active_tasks: Dict[str, TaskResult] = {}
        self.completed_tasks: List[TaskResult] = []
        self.failed_tasks: List[TaskResult] = []
        
    async def __aenter__(self):
        """异步上下文管理器入口"""
        connector = aiohttp.TCPConnector(limit=50, limit_per_host=20)
        timeout = aiohttp.ClientTimeout(total=30, connect=10)
        self.session = aiohttp.ClientSession(
            connector=connector,
            timeout=timeout,
            headers={'User-Agent': 'AsyncPressureTest/1.0'}
        )
        return self
        
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """异步上下文管理器退出"""
        if self.session:
            await self.session.close()

    async def submit_task(self, file_path: Path, work_mode: str, enable_cleaning: bool, enable_image_caption: bool) -> Optional[TaskResult]:
        """提交单个任务"""
        file_name = file_path.name
        file_size = file_path.stat().st_size
        
        task_result = TaskResult(
            task_id="",
            file_name=file_name,
            file_size_kb=round(file_size / 1024, 1),
            work_mode=work_mode,
            enable_cleaning=enable_cleaning,
            enable_image_caption=enable_image_caption,
            created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        )
        
        try:
            start_time = time.time()
            
            # 准备文件上传
            with open(file_path, 'rb') as f:
                data = aiohttp.FormData()
                data.add_field('file', f, filename=file_name, content_type='application/octet-stream')
                data.add_field('work_mode', work_mode)
                data.add_field('enable_cleaning', str(enable_cleaning).lower())
                data.add_field('enable_image_caption', str(enable_image_caption).lower())
                data.add_field('timeout_seconds', str(TASK_TIMEOUT))
                data.add_field('max_retries', str(MAX_RETRIES))
                
                # 发送请求
                async with self.session.post(f"{self.base_url}/v1/async/submit", data=data) as response:
                    submit_time = time.time() - start_time
                    task_result.submit_time = round(submit_time, 3)
                    
                    if response.status == 200:
                        result_data = await response.json()
                        # 适配新的统一响应格式
                        if result_data.get('code') == 200:
                            task_result.task_id = result_data['data']['task_id']
                            self.active_tasks[task_result.task_id] = task_result
                            return task_result
                        else:
                            task_result.error_message = result_data.get('error', {}).get('message', '提交失败')
                            task_result.error_code = result_data.get('error', {}).get('code', 'SUBMIT_FAILED')
                    else:
                        task_result.error_message = f"HTTP {response.status}: {await response.text()}"
                        
        except Exception as e:
            task_result.error_message = f"提交异常: {str(e)}"
            
        self.failed_tasks.append(task_result)
        return None

    async def monitor_task(self, task_result: TaskResult) -> TaskResult:
        """监控单个任务直到完成"""
        start_monitor_time = time.time()
        last_progress = -1
        
        try:
            while time.time() - start_monitor_time < TASK_TIMEOUT:
                # 查询任务状态
                async with self.session.get(f"{self.base_url}/v1/async/status/{task_result.task_id}") as response:
                    if response.status == 200:
                        status_data = await response.json()
                        # 适配新的统一响应格式
                        if status_data.get('code') == 200:
                            data = status_data['data']
                            task_result.status_name = data.get('status_name', 'unknown')
                            task_result.progress = data.get('progress', 0)
                            task_result.retry_count = data.get('retry_count', 0)  # 获取重试次数

                            # 记录开始处理时间
                            if not task_result.started_at and data.get('started_at'):
                                task_result.started_at = data.get('started_at')
                            
                            # 检查是否完成
                            if task_result.status_name == 'completed':
                                task_result.success = True
                                task_result.completed_at = data.get('completed_at', datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
                                task_result.processing_time = round(time.time() - start_monitor_time, 2)
                                
                                # 下载结果
                                await self._download_result(task_result)
                                break
                                
                            elif task_result.status_name in ['failed', 'timeout']:
                                task_result.error_message = data.get('error_message', '任务处理失败')
                                task_result.processing_time = round(time.time() - start_monitor_time, 2)
                                break
                                
                        else:
                            task_result.error_message = status_data.get('error', {}).get('message', '状态查询失败')
                            break
                    else:
                        task_result.error_message = f"状态查询HTTP错误: {response.status}"
                        break
                
                await asyncio.sleep(POLL_INTERVAL)
            else:
                # 超时
                task_result.error_message = f"任务监控超时 (>{TASK_TIMEOUT}s)"
                task_result.processing_time = TASK_TIMEOUT
                
        except Exception as e:
            task_result.error_message = f"监控异常: {str(e)}"
            task_result.processing_time = round(time.time() - start_monitor_time, 2)
        
        # 计算总时间
        task_result.total_time = round(task_result.submit_time + task_result.processing_time + task_result.download_time, 2)
        
        # 移动到完成列表
        if task_result.task_id in self.active_tasks:
            del self.active_tasks[task_result.task_id]
            
        if task_result.success:
            self.completed_tasks.append(task_result)
        else:
            self.failed_tasks.append(task_result)
            
        return task_result

    async def _download_result(self, task_result: TaskResult):
        """下载任务结果（支持NAS和OSS两种存储方式）"""
        start_time = time.time()
        try:
            async with self.session.get(f"{self.base_url}/v1/async/download/{task_result.task_id}") as response:
                if response.status == 200:
                    content_type = response.headers.get('content-type', '')

                    if 'application/json' in content_type:
                        # OSS存储模式：返回JSON格式的OSS路径
                        json_data = await response.json()
                        task_result.download_time = round(time.time() - start_time, 3)

                        if json_data.get('code') == 200 and 'oss_path' in json_data.get('data', {}):
                            oss_path = json_data['data']['oss_path']
                            task_result.response_size_kb = round(len(str(json_data)) / 1024, 1)
                            task_result.output_file = oss_path
                            self.logger.print_and_log(f"\n✅ OSS路径: {oss_path}")
                        else:
                            task_result.error_message = f"OSS路径返回格式错误: {json_data}"

                    elif 'application/zip' in content_type:
                        # NAS存储模式：返回ZIP文件流
                        content = await response.read()
                        task_result.response_size_kb = round(len(content) / 1024, 1)
                        task_result.download_time = round(time.time() - start_time, 3)

                        # 保存文件到zip_files目录
                        if self.zip_dir_path and content:
                            output_file = Path(self.zip_dir_path) / f"{Path(task_result.file_name).stem}_result.zip"
                            with open(output_file, 'wb') as f:
                                f.write(content)
                            task_result.output_file = str(output_file)
                            self.logger.print_and_log(f"\n✅ NAS文件已保存: {output_file.name} ({task_result.response_size_kb}KB)")

                    else:
                        # 兼容其他响应类型
                        content = await response.read()
                        task_result.response_size_kb = round(len(content) / 1024, 1)
                        task_result.download_time = round(time.time() - start_time, 3)
                        self.logger.print_and_log(f"\n⚠️ 未知响应类型: {content_type} ({task_result.response_size_kb}KB)")

                else:
                    task_result.error_message = f"下载失败: HTTP {response.status}"
                    task_result.download_time = round(time.time() - start_time, 3)

        except Exception as e:
            task_result.error_message = f"下载异常: {str(e)}"
            task_result.download_time = round(time.time() - start_time, 3)

class PerformanceMonitor:
    """性能监控器"""

    def __init__(self, logger: TestLogger):
        self.logger = logger
        self.start_time = None
        self.end_time = None
        self.peak_concurrent = 0
        self.current_concurrent = 0
        self._lock = threading.Lock()

    def start_monitoring(self):
        """开始监控"""
        self.start_time = time.time()

    def stop_monitoring(self):
        """停止监控"""
        self.end_time = time.time()

    def update_concurrent_count(self, count: int):
        """更新并发数"""
        with self._lock:
            self.current_concurrent = count
            if count > self.peak_concurrent:
                self.peak_concurrent = count

    def get_duration(self) -> float:
        """获取测试持续时间"""
        if self.start_time and self.end_time:
            return self.end_time - self.start_time
        return 0.0

class StatisticsCollector:
    """统计收集器"""

    def __init__(self, logger: TestLogger):
        self.logger = logger

    def generate_summary(self, completed_tasks: List[TaskResult], failed_tasks: List[TaskResult],
                        monitor: PerformanceMonitor, test_config: dict) -> dict:
        """生成测试总结"""
        total_tasks = len(completed_tasks) + len(failed_tasks)
        successful_tasks = len(completed_tasks)
        failed_count = len(failed_tasks)

        # 基础统计
        summary = {
            "test_info": {
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "base_url": test_config.get('base_url', ''),
                "test_data_dir": test_config.get('test_data_dir', ''),
                "work_mode": test_config.get('work_mode', ''),
                "enable_cleaning": test_config.get('enable_cleaning', False),
                "enable_image_caption": test_config.get('enable_image_caption', False),
                "concurrent_tasks": test_config.get('concurrent_tasks', 0),
                "total_files": total_tasks,
                "test_duration": f"{monitor.get_duration():.1f}s"
            },
            "performance_summary": {
                "total_tasks": total_tasks,
                "successful_tasks": successful_tasks,
                "failed_tasks": failed_count,
                "success_rate": f"{(successful_tasks/total_tasks*100):.1f}%" if total_tasks > 0 else "0.0%",
                "peak_concurrent": monitor.peak_concurrent,
                "throughput_per_minute": round(successful_tasks / (monitor.get_duration() / 60), 2) if monitor.get_duration() > 0 else 0
            }
        }

        # 时间统计
        if completed_tasks:
            submit_times = [t.submit_time for t in completed_tasks]
            processing_times = [t.processing_time for t in completed_tasks]
            download_times = [t.download_time for t in completed_tasks]
            total_times = [t.total_time for t in completed_tasks]

            summary["performance_summary"].update({
                "avg_submit_time": round(sum(submit_times) / len(submit_times), 3),
                "avg_processing_time": round(sum(processing_times) / len(processing_times), 2),
                "avg_download_time": round(sum(download_times) / len(download_times), 3),
                "avg_total_time": round(sum(total_times) / len(total_times), 2),
                "min_total_time": round(min(total_times), 2),
                "max_total_time": round(max(total_times), 2)
            })

            # 文件类型统计
            file_type_stats = defaultdict(list)
            for task in completed_tasks:
                ext = Path(task.file_name).suffix.lower()
                file_type_stats[ext].append(task.total_time)

            if len(file_type_stats) > 1:
                type_summary = {}
                for ext, times in file_type_stats.items():
                    type_summary[ext] = {
                        "count": len(times),
                        "avg_time": round(sum(times) / len(times), 2)
                    }
                summary["file_type_stats"] = type_summary

        # 错误统计
        if failed_tasks:
            error_stats = defaultdict(int)
            error_details = defaultdict(list)

            for task in failed_tasks:
                # 使用新的错误分类函数
                error_category = self.categorize_error(task.error_message)
                error_stats[error_category] += 1

                # 收集错误详情
                error_details[error_category].append({
                    "file_name": task.file_name,
                    "error_message": task.error_message,
                    "task_id": task.task_id
                })

            summary["error_stats"] = dict(error_stats)
            summary["error_details"] = dict(error_details)

        # 详细结果
        summary["detailed_results"] = [asdict(task) for task in completed_tasks + failed_tasks]

        return summary

    def categorize_error(self, error_message: str) -> str:
        """分类错误消息"""
        if not error_message:
            return "UNKNOWN_ERROR"

        error_msg = str(error_message).lower()

        # 文件格式错误
        if "不支持的文件格式" in error_msg or "unsupported file format" in error_msg:
            return "UNSUPPORTED_FORMAT"

        # 扫描版PDF错误
        if "扫描版pdf" in error_msg or "scanned pdf" in error_msg:
            return "SCANNED_PDF"

        # PDF解析错误
        if "not a textpage" in error_msg or "pdf解析" in error_msg:
            return "PDF_PARSE_ERROR"

        # 文件名长度错误
        if "file name too long" in error_msg or "文件名过长" in error_msg:
            return "FILENAME_TOO_LONG"

        # HTTP错误
        if "http" in error_msg and ("400" in error_msg or "500" in error_msg):
            return "HTTP_ERROR"

        # 超时错误
        if "timeout" in error_msg or "超时" in error_msg:
            return "TIMEOUT_ERROR"

        # 连接错误
        if "connection" in error_msg or "连接" in error_msg:
            return "CONNECTION_ERROR"

        # 内存错误
        if "memory" in error_msg or "内存" in error_msg:
            return "MEMORY_ERROR"

        # 其他错误
        return "OTHER_ERROR"

    def print_realtime_progress(self, active_count: int, completed_count: int, failed_count: int,
                              total_count: int, elapsed_time: float):
        """打印实时进度"""
        progress_percent = ((completed_count + failed_count) / total_count * 100) if total_count > 0 else 0
        throughput = (completed_count + failed_count) / (elapsed_time / 60) if elapsed_time > 0 else 0

        self.logger.print_and_log(
            f"\r📊 进度: {progress_percent:.1f}% | "
            f"活跃: {active_count:>2} | 完成: {completed_count:>2} | 失败: {failed_count:>2} | "
            f"吞吐量: {throughput:>5.1f}/min | 用时: {elapsed_time:>3.0f}s",
            end=""
        )


def create_test_session_dir(work_mode: str, concurrent_tasks: int) -> Tuple[str, str]:
    """创建测试会话目录"""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M")
    session_dir_name = f"async_pressure_test_{work_mode}_c{concurrent_tasks}_{timestamp}"
    session_dir_path = Path(OUTPUT_DIR) / session_dir_name

    session_dir_path.mkdir(exist_ok=True, parents=True)
    zip_dir_path = session_dir_path / "zip_files"
    zip_dir_path.mkdir(exist_ok=True, parents=True)

    return str(session_dir_path), str(zip_dir_path)

def get_test_files(test_dir: str, max_files: int) -> List[Path]:
    """获取测试文件列表"""
    test_data_path = Path(test_dir)
    if not test_data_path.exists():
        return []

    test_files = []
    for file_path in test_data_path.iterdir():
        if file_path.is_file() and not file_path.name.startswith('.'):
            test_files.append(file_path)

    # 排序并限制数量
    test_files.sort(key=lambda x: x.name)
    return test_files[:max_files]

async def check_service_health(base_url: str, logger: TestLogger) -> bool:
    """检查服务健康状态"""
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(f"{base_url}/docs", timeout=aiohttp.ClientTimeout(total=10)) as response:
                if response.status == 200:
                    logger.print_and_log("✅ 异步服务状态正常")
                    return True
                else:
                    logger.print_and_log(f"⚠️  异步服务响应异常: HTTP {response.status}")
                    return False
    except Exception as e:
        logger.print_and_log("❌ 异步服务连接失败，请检查:")
        logger.print_and_log(f"   - 服务是否启动")
        logger.print_and_log(f"   - 服务地址是否正确: {base_url}")
        logger.print_and_log(f"   - 网络连接是否正常")
        logger.print_and_log(f"   - 错误详情: {str(e)}")
        return False

async def check_consumer_instances(logger: TestLogger, expected_concurrent: int = None) -> dict:
    """检查消费者实例状态"""
    try:
        import subprocess
        import re

        # 检查消费者进程（使用pgrep更精确地查找主进程）
        result = subprocess.run(['pgrep', '-f', 'python.*start_consumer.py'],
                              capture_output=True, text=True)

        if result.returncode == 0:
            all_pids = result.stdout.strip().split('\n')
            # 过滤掉空行
            all_pids = [pid for pid in all_pids if pid.strip()]

            # 找出主进程（通常是最早启动的，PID最小的）
            consumer_processes = []
            for pid in all_pids:
                # 检查进程的父子关系，只保留主进程
                ppid_result = subprocess.run(['ps', '-o', 'ppid=', '-p', pid],
                                           capture_output=True, text=True)
                if ppid_result.returncode == 0:
                    ppid = ppid_result.stdout.strip()
                    # 如果父进程不在我们的PID列表中，说明这是主进程
                    if ppid not in all_pids:
                        consumer_processes.append({'pid': pid})
        else:
            consumer_processes = []

        consumer_count = len(consumer_processes)

        # 检查进程池配置 (使用配置的默认进程数)
        processes_per_consumer = DEFAULT_PROCESS_COUNT
        total_processing_capacity = consumer_count * processes_per_consumer

        logger.print_and_log(f"🔍 消费者实例检测:")
        logger.print_and_log(f"   消费者实例数: {consumer_count}")
        logger.print_and_log(f"   每实例进程数: {processes_per_consumer}")
        logger.print_and_log(f"   总处理能力: {total_processing_capacity} 并发")

        if consumer_count == 0:
            logger.print_and_log("⚠️  警告: 没有检测到消费者实例!")
            logger.print_and_log("💡 启动消费者: python scripts/start_consumer.py")
            return {'status': 'no_consumers', 'count': 0, 'capacity': 0}

        if expected_concurrent and expected_concurrent > total_processing_capacity:
            logger.print_and_log(f"⚠️  警告: 测试并发数({expected_concurrent}) > 处理能力({total_processing_capacity})")
            logger.print_and_log(f"💡 建议: 启动更多消费者实例或降低并发数")
            return {'status': 'insufficient_capacity', 'count': consumer_count, 'capacity': total_processing_capacity}

        logger.print_and_log("✅ 消费者实例配置合理")
        return {'status': 'ok', 'count': consumer_count, 'capacity': total_processing_capacity}

    except Exception as e:
        logger.print_and_log(f"⚠️  消费者检测失败: {str(e)}")
        return {'status': 'check_failed', 'count': 0, 'capacity': 0}

def print_summary(completed_tasks: List[TaskResult], failed_tasks: List[TaskResult],
                 monitor: PerformanceMonitor, logger: TestLogger):
    """打印测试总结"""
    logger.print_and_log("\n" + "="*80)
    logger.print_and_log("📊 异步压力测试总结")
    logger.print_and_log("="*80)

    total_tests = len(completed_tasks) + len(failed_tasks)
    successful_tests = len(completed_tasks)
    failed_tests = len(failed_tasks)

    logger.print_and_log(f"总任务数: {total_tests}")
    logger.print_and_log(f"成功数: {successful_tests} ✅")
    logger.print_and_log(f"失败数: {failed_tests} ❌")
    logger.print_and_log(f"成功率: {successful_tests/total_tests*100:.1f}%" if total_tests > 0 else "成功率: 0.0%")
    logger.print_and_log(f"峰值并发: {monitor.peak_concurrent}")
    logger.print_and_log(f"测试耗时: {monitor.get_duration():.1f}s")

    if successful_tests > 0:
        throughput = successful_tests / (monitor.get_duration() / 60)
        logger.print_and_log(f"处理吞吐量: {throughput:.2f} 任务/分钟")

    if completed_tasks:
        submit_times = [t.submit_time for t in completed_tasks]
        processing_times = [t.processing_time for t in completed_tasks]
        download_times = [t.download_time for t in completed_tasks]
        total_times = [t.total_time for t in completed_tasks]

        logger.print_and_log(f"\n⏱️  时间统计:")
        logger.print_and_log(f"   平均提交时间: {sum(submit_times)/len(submit_times):.3f}s")
        logger.print_and_log(f"   平均处理时间: {sum(processing_times)/len(processing_times):.2f}s")
        logger.print_and_log(f"   平均下载时间: {sum(download_times)/len(download_times):.3f}s")
        logger.print_and_log(f"   平均总时间: {sum(total_times)/len(total_times):.2f}s")
        logger.print_and_log(f"   最短总时间: {min(total_times):.2f}s")
        logger.print_and_log(f"   最长总时间: {max(total_times):.2f}s")

        # 按文件类型统计
        file_types = defaultdict(list)
        for task in completed_tasks:
            ext = Path(task.file_name).suffix.lower()
            file_types[ext].append(task.total_time)

        if len(file_types) > 1:
            logger.print_and_log(f"\n📁 按文件类型统计:")
            for ext, times in file_types.items():
                avg_time = sum(times) / len(times)
                logger.print_and_log(f"   {ext}: 平均 {avg_time:.2f}s ({len(times)}个文件)")

    if failed_tasks:
        logger.print_and_log(f"\n❌ 失败详情:")

        # 使用新的错误分类
        error_counts = defaultdict(int)
        error_examples = defaultdict(list)

        for task in failed_tasks:
            error_category = categorize_error(task.error_message)
            error_counts[error_category] += 1
            if len(error_examples[error_category]) < 3:  # 每种错误最多保存3个例子
                error_examples[error_category].append({
                    'file_name': task.file_name,
                    'error_message': task.error_message
                })

        # 按错误数量排序显示
        sorted_errors = sorted(error_counts.items(), key=lambda x: x[1], reverse=True)

        for error_category, count in sorted_errors:
            logger.print_and_log(f"   📋 {error_category}: {count}个任务")

            # 显示该类错误的示例
            examples = error_examples[error_category]
            for i, example in enumerate(examples, 1):
                logger.print_and_log(f"      {i}. {example['file_name']}")
                logger.print_and_log(f"         错误: {example['error_message']}")

            if count > len(examples):
                logger.print_and_log(f"         ... 还有 {count - len(examples)} 个类似错误")
            logger.print_and_log("")  # 空行分隔

    # 下载文件统计
    downloaded_files = [task for task in completed_tasks if hasattr(task, 'output_file') and task.output_file]
    if downloaded_files:
        total_size_kb = sum(task.response_size_kb for task in downloaded_files if hasattr(task, 'response_size_kb'))
        logger.print_and_log(f"\n📦 下载文件统计:")
        logger.print_and_log(f"   成功下载: {len(downloaded_files)} 个文件")
        logger.print_and_log(f"   总大小: {total_size_kb:.1f} KB ({total_size_kb/1024:.1f} MB)")
        logger.print_and_log(f"   平均文件大小: {total_size_kb/len(downloaded_files):.1f} KB")
    elif completed_tasks:
        logger.print_and_log(f"\n📦 下载文件统计:")
        logger.print_and_log(f"   ⚠️  没有文件被保存到zip_files目录")

def categorize_error(error_message: str) -> str:
    """分类错误消息（全局函数）"""
    if not error_message:
        return "UNKNOWN_ERROR"

    error_msg = str(error_message).lower()

    # 文件格式错误
    if "不支持的文件格式" in error_msg or "unsupported file format" in error_msg:
        return "UNSUPPORTED_FORMAT"

    # 扫描版PDF错误
    if "扫描版pdf" in error_msg or "scanned pdf" in error_msg:
        return "SCANNED_PDF"

    # PDF解析错误
    if "not a textpage" in error_msg or "pdf解析" in error_msg:
        return "PDF_PARSE_ERROR"

    # 文件名长度错误
    if "file name too long" in error_msg or "文件名过长" in error_msg:
        return "FILENAME_TOO_LONG"

    # HTTP错误
    if "http" in error_msg and ("400" in error_msg or "500" in error_msg):
        return "HTTP_ERROR"

    # 超时错误
    if "timeout" in error_msg or "超时" in error_msg:
        return "TIMEOUT_ERROR"

    # 连接错误
    if "connection" in error_msg or "连接" in error_msg:
        return "CONNECTION_ERROR"

    # 内存错误
    if "memory" in error_msg or "内存" in error_msg:
        return "MEMORY_ERROR"

    # 其他错误
    return "OTHER_ERROR"

def parse_arguments():
    """解析命令行参数"""
    parser = argparse.ArgumentParser(
        description="异步文件清洗接口压力测试脚本 - 支持并发任务和性能监控",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  python test_docs/async_pressure_test.py                              # 使用默认配置
  python test_docs/async_pressure_test.py --concurrent 10             # 10个并发任务
  python test_docs/async_pressure_test.py --mode auto                 # 测试auto模式
  python test_docs/async_pressure_test.py --enable-cleaning           # 启用清洗模式
  python test_docs/async_pressure_test.py --max-files 50              # 测试50个文件
  python test_docs/async_pressure_test.py --url http://localhost:8080 # 指定服务地址

支持的工作模式:
  - rule: 规则模式（基于规则的文档处理）
  - ocr: OCR模式（使用OCR识别，适合图片文档）
  - auto: 自动模式（自动选择最佳处理方式）

压力测试特性:
  - 并发任务提交和管理
  - 实时进度监控和统计
  - 详细的性能分析报告
  - 错误分类和重试机制
        """
    )

    parser.add_argument(
        "--concurrent", "-c",
        type=int,
        default=CONCURRENT_TASKS,
        help=f"并发任务数 (默认: {CONCURRENT_TASKS})"
    )

    parser.add_argument(
        "--mode", "-m",
        choices=["rule", "ocr", "auto"],
        default=WORK_MODE,
        help=f"工作模式 (默认: {WORK_MODE})"
    )

    parser.add_argument(
        "--enable-cleaning",
        action="store_true",
        default=ENABLE_CLEANING,
        help=f"启用清洗模式 (默认: {'启用' if ENABLE_CLEANING else '禁用'})"
    )

    parser.add_argument(
        "--enable-image-caption",
        action="store_true",
        default=ENABLE_IMAGE_CAPTION,
        help=f"启用图片描述功能 (默认: {'启用' if ENABLE_IMAGE_CAPTION else '禁用'})"
    )

    parser.add_argument(
        "--max-files", "-n",
        type=int,
        default=MAX_TEST_FILES,
        help=f"最大测试文件数 (默认: {MAX_TEST_FILES})"
    )

    parser.add_argument(
        "--url", "-u",
        default=BASE_URL,
        help=f"服务地址 (默认: {BASE_URL})"
    )

    parser.add_argument(
        "--test-dir", "-d",
        default=TEST_DATA_DIR,
        help=f"测试数据目录 (默认: {TEST_DATA_DIR})"
    )

    parser.add_argument(
        "--output-dir", "-o",
        default=OUTPUT_DIR,
        help=f"结果保存目录 (默认: {OUTPUT_DIR})"
    )

    parser.add_argument(
        "--poll-interval", "-p",
        type=int,
        default=POLL_INTERVAL,
        help=f"状态轮询间隔(秒) (默认: {POLL_INTERVAL})"
    )

    parser.add_argument(
        "--task-timeout", "-t",
        type=int,
        default=TASK_TIMEOUT,
        help=f"单任务超时时间(秒) (默认: {TASK_TIMEOUT})"
    )

    parser.add_argument(
        "--process-count", "-pc",
        type=int,
        default=DEFAULT_PROCESS_COUNT,
        help=f"消费者进程池进程数 (默认: {DEFAULT_PROCESS_COUNT})"
    )

    return parser.parse_args()

async def run_pressure_test(args):
    """运行压力测试"""
    # 更新全局配置
    global BASE_URL, TEST_DATA_DIR, OUTPUT_DIR, WORK_MODE, ENABLE_CLEANING, ENABLE_IMAGE_CAPTION
    global MAX_TEST_FILES, CONCURRENT_TASKS, POLL_INTERVAL, TASK_TIMEOUT

    BASE_URL = args.url
    TEST_DATA_DIR = args.test_dir
    OUTPUT_DIR = args.output_dir
    WORK_MODE = args.mode
    ENABLE_CLEANING = args.enable_cleaning
    ENABLE_IMAGE_CAPTION = args.enable_image_caption
    MAX_TEST_FILES = args.max_files
    CONCURRENT_TASKS = args.concurrent
    POLL_INTERVAL = args.poll_interval
    TASK_TIMEOUT = args.task_timeout

    # 创建测试会话目录
    session_dir_path, zip_dir_path = create_test_session_dir(WORK_MODE, CONCURRENT_TASKS)

    # 设置日志文件路径
    session_path = Path(session_dir_path)
    log_file_path = session_path / "test_console_log.txt"
    json_report_path = session_path / f"async_pressure_test_{WORK_MODE}_c{CONCURRENT_TASKS}.json"

    # 初始化日志记录器
    logger = TestLogger(str(log_file_path))

    try:
        logger.print_and_log("🚀 开始异步接口压力测试")
        logger.print_and_log(f"📍 服务地址: {BASE_URL}")
        logger.print_and_log(f"📂 测试数据目录: {TEST_DATA_DIR}")
        logger.print_and_log(f"💾 会话目录: {session_dir_path}")
        logger.print_and_log(f"📦 ZIP文件目录: {zip_dir_path}")
        logger.print_and_log(f"🔧 工作模式: {WORK_MODE}")
        logger.print_and_log(f"🧹 清洗模式: {'启用' if ENABLE_CLEANING else '禁用'}")
        logger.print_and_log(f"🖼️ 图片描述: {'启用' if ENABLE_IMAGE_CAPTION else '禁用'}")
        logger.print_and_log(f"⚡ 并发任务数: {CONCURRENT_TASKS}")
        logger.print_and_log(f"🔧 进程池进程数: {args.process_count}")
        logger.print_and_log(f"📊 最大测试文件数: {MAX_TEST_FILES}")
        logger.print_and_log(f"⏱️  轮询间隔: {POLL_INTERVAL}s")
        logger.print_and_log(f"⏰ 任务超时: {TASK_TIMEOUT}s")
        logger.print_and_log(f"📝 控制台日志: {log_file_path}")
        logger.print_and_log(f"📋 测试报告: {json_report_path}")

        # 检查服务健康状态
        logger.print_and_log("\n🔍 检查异步服务状态...")
        if not await check_service_health(BASE_URL, logger):
            logger.print_and_log("\n❌ 异步服务不可用，测试终止")
            return

        # 检查消费者实例状态
        logger.print_and_log("\n🔍 检查消费者实例状态...")
        consumer_status = await check_consumer_instances(logger, CONCURRENT_TASKS)

        if consumer_status['status'] == 'no_consumers':
            logger.print_and_log("\n❌ 没有消费者实例，测试将会超时，建议先启动消费者")
            logger.print_and_log("是否继续测试? (可能全部超时)")
        elif consumer_status['status'] == 'insufficient_capacity':
            logger.print_and_log(f"\n⚠️  消费者处理能力不足，可能出现排队等待")
            logger.print_and_log(f"建议: 启动 {(CONCURRENT_TASKS + consumer_status['capacity'] - 1) // consumer_status['capacity']} 个消费者实例")

        # 获取测试文件
        test_files = get_test_files(TEST_DATA_DIR, MAX_TEST_FILES)
        if not test_files:
            logger.print_and_log("\n❌ 没有找到测试文件")
            return

        logger.print_and_log(f"\n📋 找到 {len(test_files)} 个测试文件，将进行压力测试")

        # 初始化监控器和统计器
        monitor = PerformanceMonitor(logger)
        stats_collector = StatisticsCollector(logger)

        # 开始压力测试
        monitor.start_monitoring()
        logger.print_and_log(f"\n🧪 开始并发压力测试 (并发数: {CONCURRENT_TASKS})...")

        async with AsyncTaskManager(BASE_URL, logger, CONCURRENT_TASKS, zip_dir_path) as task_manager:
            # 创建信号量控制并发数
            semaphore = asyncio.Semaphore(CONCURRENT_TASKS)

            async def process_single_file(file_path: Path):
                """处理单个文件的完整流程"""
                async with semaphore:
                    monitor.update_concurrent_count(CONCURRENT_TASKS - semaphore._value)

                    # 提交任务
                    task_result = await task_manager.submit_task(file_path, WORK_MODE, ENABLE_CLEANING, ENABLE_IMAGE_CAPTION)
                    if task_result:
                        # 监控任务直到完成
                        return await task_manager.monitor_task(task_result)
                    else:
                        # 提交失败，从失败列表中获取结果
                        for failed_task in task_manager.failed_tasks:
                            if failed_task.file_name == file_path.name:
                                return failed_task
                        return None

            # 创建所有任务
            tasks = [process_single_file(file_path) for file_path in test_files]

            # 实时进度监控
            completed_count = 0
            failed_count = 0
            start_time = time.time()

            # 使用as_completed来获取完成的任务
            for coro in asyncio.as_completed(tasks):
                try:
                    result = await coro
                    if result:
                        if result.success:
                            completed_count += 1
                        else:
                            failed_count += 1

                    # 更新实时进度
                    elapsed_time = time.time() - start_time
                    active_count = len(tasks) - completed_count - failed_count
                    stats_collector.print_realtime_progress(
                        active_count, completed_count, failed_count, len(test_files), elapsed_time
                    )

                except Exception as e:
                    logger.print_and_log(f"\n❌ 任务执行异常: {str(e)}")
                    failed_count += 1

        # 停止监控
        monitor.stop_monitoring()
        logger.print_and_log("\n")  # 换行

        # 生成测试配置信息
        test_config = {
            'base_url': BASE_URL,
            'test_data_dir': TEST_DATA_DIR,
            'work_mode': WORK_MODE,
            'enable_cleaning': ENABLE_CLEANING,
            'enable_image_caption': ENABLE_IMAGE_CAPTION,
            'concurrent_tasks': CONCURRENT_TASKS,
            'max_files': MAX_TEST_FILES,
            'poll_interval': POLL_INTERVAL,
            'task_timeout': TASK_TIMEOUT
        }

        # 生成并保存测试报告
        test_summary = stats_collector.generate_summary(
            task_manager.completed_tasks,
            task_manager.failed_tasks,
            monitor,
            test_config
        )

        with open(str(json_report_path), 'w', encoding='utf-8') as f:
            json.dump(test_summary, f, ensure_ascii=False, indent=2)

        # 输出测试总结
        print_summary(task_manager.completed_tasks, task_manager.failed_tasks, monitor, logger)

        logger.print_and_log(f"\n📄 详细测试报告已保存到: {json_report_path}")
        logger.print_and_log(f"📝 控制台日志已保存到: {log_file_path}")
        logger.print_and_log(f"📁 会话目录: {session_dir_path}")
        logger.print_and_log("\n🎉 异步压力测试完成!")

    except KeyboardInterrupt:
        logger.print_and_log("\n\n⚠️  测试被用户中断")
    except Exception as e:
        logger.print_and_log(f"\n💥 测试执行异常: {str(e)}")
        import traceback
        logger.print_and_log(traceback.format_exc())
    finally:
        # 确保关闭日志文件
        logger.close()

def main():
    """主函数"""
    args = parse_arguments()

    # 运行异步压力测试
    try:
        asyncio.run(run_pressure_test(args))
    except KeyboardInterrupt:
        print("\n⚠️  程序被用户中断")
        sys.exit(1)
    except Exception as e:
        print(f"💥 程序执行异常: {str(e)}")
        sys.exit(1)

if __name__ == "__main__":
    main()
