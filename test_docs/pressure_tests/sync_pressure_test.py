#!/usr/bin/env python3
"""
同步文件清洗接口压力测试脚本

这是一个专为同步接口设计的压力测试工具，与异步压测脚本保持相同的功能和风格。

快速开始:
  python test_docs/sync_pressure_test.py                           # 使用默认配置
  python test_docs/sync_pressure_test.py --concurrent 5           # 5个并发任务
  python test_docs/sync_pressure_test.py --mode auto              # 测试auto模式
  python test_docs/sync_pressure_test.py --enable-cleaning        # 启用清洗模式
  python test_docs/sync_pressure_test.py --timeout 300           # 设置超时时间
  python test_docs/sync_pressure_test.py --help                   # 查看所有选项

主要功能:
1. 支持并发同步请求测试
2. 实时性能监控和统计
3. 详细的响应时间分析
4. 完整的同步处理生命周期测试
5. 实时日志记录和会话管理
6. 错误处理和分类统计

压力测试特性:
- 并发同步请求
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
CONCURRENT_TASKS = 5         # 默认并发任务数（同步接口建议较低）
MAX_TEST_FILES = 1          # 最大测试文件数
SYNC_TIMEOUT = 600          # 同步请求超时时间(秒)
MAX_RETRIES = 1             # 最大重试次数

# 工作模式配置
WORK_MODE = "rule"          # rule/ocr/auto
ENABLE_CLEANING = False     # 清洗模式
ENABLE_IMAGE_CAPTION = True # 图片描述功能

@dataclass
class SyncTaskResult:
    """同步任务结果数据类"""
    task_id: str
    file_name: str
    file_size_kb: float
    work_mode: str
    enable_cleaning: bool
    enable_image_caption: bool
    
    # 时间统计
    request_time: float = 0.0
    processing_time: float = 0.0
    total_time: float = 0.0
    
    # 状态信息
    success: bool = False
    retry_count: int = 0
    
    # 错误信息
    error_message: Optional[str] = None
    error_code: Optional[str] = None
    
    # 响应信息
    response_size_kb: float = 0.0
    output_info: Optional[str] = None
    storage_type: str = "unknown"
    
    # 时间戳
    created_at: str = ""
    completed_at: Optional[str] = None

class TestLogger:
    """日志记录器（复用异步脚本的实现）"""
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

class SyncTaskManager:
    """同步任务管理器"""
    
    def __init__(self, base_url: str, logger: TestLogger, concurrent_tasks: int = 5, zip_dir_path: str = None):
        self.base_url = base_url
        self.logger = logger
        self.concurrent_tasks = concurrent_tasks
        self.zip_dir_path = zip_dir_path
        self.session = None
        self.completed_tasks: List[SyncTaskResult] = []
        self.failed_tasks: List[SyncTaskResult] = []
        
    async def __aenter__(self):
        """异步上下文管理器入口"""
        connector = aiohttp.TCPConnector(limit=50, limit_per_host=20)
        timeout = aiohttp.ClientTimeout(total=SYNC_TIMEOUT + 60, connect=10)  # 给HTTP请求额外时间
        self.session = aiohttp.ClientSession(
            connector=connector,
            timeout=timeout,
            headers={'User-Agent': 'SyncPressureTest/1.0'}
        )
        return self
        
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """异步上下文管理器退出"""
        if self.session:
            await self.session.close()

    async def process_file_sync(self, file_path: Path, work_mode: str, enable_cleaning: bool, enable_image_caption: bool) -> SyncTaskResult:
        """同步处理单个文件"""
        file_name = file_path.name
        file_size = file_path.stat().st_size
        
        task_result = SyncTaskResult(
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
                data.add_field('timeout_seconds', str(SYNC_TIMEOUT))
                
                # 发送同步请求
                async with self.session.post(f"{self.base_url}/v1/sync/process", data=data) as response:
                    request_time = time.time() - start_time
                    task_result.request_time = round(request_time, 3)
                    task_result.total_time = round(request_time, 3)
                    task_result.completed_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    
                    if response.status == 200:
                        content_type = response.headers.get('content-type', '')
                        
                        if 'application/json' in content_type:
                            # OSS存储模式：JSON响应
                            result_data = await response.json()
                            task_result.response_size_kb = round(len(str(result_data)) / 1024, 1)
                            task_result.storage_type = "oss"
                            
                            if result_data.get('code') == 200:
                                data = result_data['data']
                                task_result.task_id = data.get('task_id', '')
                                task_result.processing_time = data.get('processing_time', 0)
                                task_result.output_info = data.get('oss_path', '')
                                task_result.success = True
                                
                                self.logger.print_and_log(f"\n✅ OSS路径: {task_result.output_info}")
                            else:
                                task_result.error_message = result_data.get('message', '处理失败')
                                task_result.error_code = str(result_data.get('code', 'UNKNOWN'))
                                
                        elif 'application/zip' in content_type:
                            # NAS存储模式：ZIP文件流
                            content = await response.read()
                            task_result.response_size_kb = round(len(content) / 1024, 1)
                            task_result.storage_type = "nas"
                            task_result.success = True
                            
                            # 保存文件到zip_files目录
                            if self.zip_dir_path and content:
                                output_file = Path(self.zip_dir_path) / f"{Path(file_name).stem}_result.zip"
                                with open(output_file, 'wb') as f:
                                    f.write(content)
                                task_result.output_info = str(output_file)
                                self.logger.print_and_log(f"\n✅ NAS文件已保存: {output_file.name} ({task_result.response_size_kb}KB)")
                            else:
                                task_result.output_info = f"ZIP文件 ({task_result.response_size_kb}KB)"
                                
                        else:
                            # 其他响应类型
                            content = await response.read()
                            task_result.response_size_kb = round(len(content) / 1024, 1)
                            task_result.storage_type = "unknown"
                            task_result.success = True
                            task_result.output_info = f"未知类型 ({task_result.response_size_kb}KB)"
                            self.logger.print_and_log(f"\n⚠️ 未知响应类型: {content_type}")
                            
                    else:
                        # HTTP错误
                        error_text = await response.text()
                        task_result.error_message = f"HTTP {response.status}: {error_text}"
                        task_result.error_code = str(response.status)
                        
        except asyncio.TimeoutError:
            task_result.error_message = f"请求超时 (>{SYNC_TIMEOUT}s)"
            task_result.error_code = "TIMEOUT"
            task_result.total_time = SYNC_TIMEOUT
        except Exception as e:
            task_result.error_message = f"请求异常: {str(e)}"
            task_result.error_code = "EXCEPTION"
            task_result.total_time = round(time.time() - start_time, 3)
        
        # 添加到对应列表
        if task_result.success:
            self.completed_tasks.append(task_result)
        else:
            self.failed_tasks.append(task_result)
            
        return task_result

class PerformanceMonitor:
    """性能监控器（复用异步脚本的实现）"""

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
    """统计收集器（适配同步接口）"""

    def __init__(self, logger: TestLogger):
        self.logger = logger

    def generate_summary(self, completed_tasks: List[SyncTaskResult], failed_tasks: List[SyncTaskResult],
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
                "test_duration": f"{monitor.get_duration():.1f}s",
                "test_type": "sync"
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
            request_times = [t.request_time for t in completed_tasks]
            processing_times = [t.processing_time for t in completed_tasks if t.processing_time > 0]
            total_times = [t.total_time for t in completed_tasks]

            summary["performance_summary"].update({
                "avg_request_time": round(sum(request_times) / len(request_times), 3),
                "avg_processing_time": round(sum(processing_times) / len(processing_times), 2) if processing_times else 0,
                "avg_total_time": round(sum(total_times) / len(total_times), 2),
                "min_total_time": round(min(total_times), 2),
                "max_total_time": round(max(total_times), 2)
            })

            # 存储类型统计
            storage_stats = defaultdict(int)
            for task in completed_tasks:
                storage_stats[task.storage_type] += 1

            if storage_stats:
                summary["storage_type_stats"] = dict(storage_stats)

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
                error_category = self.categorize_error(task.error_message)
                error_stats[error_category] += 1

                error_details[error_category].append({
                    "file_name": task.file_name,
                    "error_message": task.error_message,
                    "error_code": task.error_code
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
    session_dir_name = f"sync_pressure_test_{work_mode}_c{concurrent_tasks}_{timestamp}"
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
    """检查同步服务健康状态"""
    try:
        async with aiohttp.ClientSession() as session:
            # 检查同步服务健康接口
            async with session.get(f"{base_url}/v1/sync/health", timeout=aiohttp.ClientTimeout(total=10)) as response:
                if response.status == 200:
                    result_data = await response.json()
                    if result_data.get('code') == 200:
                        data = result_data.get('data', {})
                        logger.print_and_log("✅ 同步服务状态正常")
                        logger.print_and_log(f"   - 处理器状态: {data.get('processor_status', 'unknown')}")
                        logger.print_and_log(f"   - 存储类型: {data.get('storage_type', 'unknown')}")
                        logger.print_and_log(f"   - 最大超时: {data.get('max_timeout', 'unknown')}s")
                        return True
                    else:
                        logger.print_and_log(f"⚠️  同步服务健康检查异常: {result_data.get('message', 'Unknown')}")
                        return False
                else:
                    logger.print_and_log(f"⚠️  同步服务响应异常: HTTP {response.status}")
                    return False
    except Exception as e:
        logger.print_and_log("❌ 同步服务连接失败，请检查:")
        logger.print_and_log(f"   - 服务是否启动")
        logger.print_and_log(f"   - 服务地址是否正确: {base_url}")
        logger.print_and_log(f"   - 网络连接是否正常")
        logger.print_and_log(f"   - 错误详情: {str(e)}")
        return False

def print_summary(completed_tasks: List[SyncTaskResult], failed_tasks: List[SyncTaskResult],
                 monitor: PerformanceMonitor, logger: TestLogger):
    """打印测试总结"""
    logger.print_and_log("\n" + "="*80)
    logger.print_and_log("📊 同步压力测试总结")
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
        request_times = [t.request_time for t in completed_tasks]
        processing_times = [t.processing_time for t in completed_tasks if t.processing_time > 0]
        total_times = [t.total_time for t in completed_tasks]

        logger.print_and_log(f"\n⏱️  时间统计:")
        logger.print_and_log(f"   平均请求时间: {sum(request_times)/len(request_times):.3f}s")
        if processing_times:
            logger.print_and_log(f"   平均处理时间: {sum(processing_times)/len(processing_times):.2f}s")
        logger.print_and_log(f"   平均总时间: {sum(total_times)/len(total_times):.2f}s")
        logger.print_and_log(f"   最短总时间: {min(total_times):.2f}s")
        logger.print_and_log(f"   最长总时间: {max(total_times):.2f}s")

        # 按存储类型统计
        storage_types = defaultdict(list)
        for task in completed_tasks:
            storage_types[task.storage_type].append(task.total_time)

        if len(storage_types) > 1:
            logger.print_and_log(f"\n💾 按存储类型统计:")
            for storage_type, times in storage_types.items():
                avg_time = sum(times) / len(times)
                logger.print_and_log(f"   {storage_type}: 平均 {avg_time:.2f}s ({len(times)}个文件)")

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

        # 错误分类统计
        error_counts = defaultdict(int)
        error_examples = defaultdict(list)

        stats_collector = StatisticsCollector(logger)
        for task in failed_tasks:
            error_category = stats_collector.categorize_error(task.error_message)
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
    downloaded_files = [task for task in completed_tasks if task.output_info and task.storage_type in ['nas', 'oss']]
    if downloaded_files:
        total_size_kb = sum(task.response_size_kb for task in downloaded_files)
        logger.print_and_log(f"\n📦 响应文件统计:")
        logger.print_and_log(f"   成功响应: {len(downloaded_files)} 个文件")
        logger.print_and_log(f"   总大小: {total_size_kb:.1f} KB ({total_size_kb/1024:.1f} MB)")
        logger.print_and_log(f"   平均文件大小: {total_size_kb/len(downloaded_files):.1f} KB")

        # 按存储类型分组统计
        nas_files = [task for task in downloaded_files if task.storage_type == 'nas']
        oss_files = [task for task in downloaded_files if task.storage_type == 'oss']

        if nas_files:
            logger.print_and_log(f"   NAS存储: {len(nas_files)} 个ZIP文件")
        if oss_files:
            logger.print_and_log(f"   OSS存储: {len(oss_files)} 个路径响应")
    elif completed_tasks:
        logger.print_and_log(f"\n📦 响应文件统计:")
        logger.print_and_log(f"   ⚠️  没有有效的响应文件信息")

def parse_arguments():
    """解析命令行参数"""
    parser = argparse.ArgumentParser(
        description="同步文件清洗接口压力测试脚本 - 支持并发同步请求和性能监控",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  python test_docs/sync_pressure_test.py                              # 使用默认配置
  python test_docs/sync_pressure_test.py --concurrent 5              # 5个并发任务
  python test_docs/sync_pressure_test.py --mode auto                 # 测试auto模式
  python test_docs/sync_pressure_test.py --enable-cleaning           # 启用清洗模式
  python test_docs/sync_pressure_test.py --max-files 30              # 测试30个文件
  python test_docs/sync_pressure_test.py --timeout 300               # 设置超时300秒
  python test_docs/sync_pressure_test.py --url http://localhost:8080 # 指定服务地址

支持的工作模式:
  - rule: 规则模式（基于规则的文档处理）
  - ocr: OCR模式（使用OCR识别，适合图片文档）
  - auto: 自动模式（自动选择最佳处理方式）

压力测试特性:
  - 并发同步请求测试
  - 实时进度监控和统计
  - 详细的性能分析报告
  - 错误分类和统计分析
        """
    )

    parser.add_argument(
        "--concurrent", "-c",
        type=int,
        default=CONCURRENT_TASKS,
        help=f"并发任务数 (默认: {CONCURRENT_TASKS}，建议不超过10)"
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
        "--timeout", "-t",
        type=int,
        default=SYNC_TIMEOUT,
        help=f"同步请求超时时间(秒) (默认: {SYNC_TIMEOUT})"
    )

    return parser.parse_args()

async def run_pressure_test(args):
    """运行同步压力测试"""
    # 更新全局配置
    global BASE_URL, TEST_DATA_DIR, OUTPUT_DIR, WORK_MODE, ENABLE_CLEANING, ENABLE_IMAGE_CAPTION
    global MAX_TEST_FILES, CONCURRENT_TASKS, SYNC_TIMEOUT

    BASE_URL = args.url
    TEST_DATA_DIR = args.test_dir
    OUTPUT_DIR = args.output_dir
    WORK_MODE = args.mode
    ENABLE_CLEANING = args.enable_cleaning
    ENABLE_IMAGE_CAPTION = args.enable_image_caption
    MAX_TEST_FILES = args.max_files
    CONCURRENT_TASKS = args.concurrent
    SYNC_TIMEOUT = args.timeout

    # 创建测试会话目录
    session_dir_path, zip_dir_path = create_test_session_dir(WORK_MODE, CONCURRENT_TASKS)

    # 设置日志文件路径
    session_path = Path(session_dir_path)
    log_file_path = session_path / "test_console_log.txt"
    json_report_path = session_path / f"sync_pressure_test_{WORK_MODE}_c{CONCURRENT_TASKS}.json"

    # 初始化日志记录器
    logger = TestLogger(str(log_file_path))

    try:
        logger.print_and_log("🚀 开始同步接口压力测试")
        logger.print_and_log(f"📍 服务地址: {BASE_URL}")
        logger.print_and_log(f"📂 测试数据目录: {TEST_DATA_DIR}")
        logger.print_and_log(f"💾 会话目录: {session_dir_path}")
        logger.print_and_log(f"📦 ZIP文件目录: {zip_dir_path}")
        logger.print_and_log(f"🔧 工作模式: {WORK_MODE}")
        logger.print_and_log(f"🧹 清洗模式: {'启用' if ENABLE_CLEANING else '禁用'}")
        logger.print_and_log(f"🖼️ 图片描述: {'启用' if ENABLE_IMAGE_CAPTION else '禁用'}")
        logger.print_and_log(f"⚡ 并发任务数: {CONCURRENT_TASKS}")
        logger.print_and_log(f"📊 最大测试文件数: {MAX_TEST_FILES}")
        logger.print_and_log(f"⏰ 请求超时: {SYNC_TIMEOUT}s")
        logger.print_and_log(f"📝 控制台日志: {log_file_path}")
        logger.print_and_log(f"📋 测试报告: {json_report_path}")

        # 检查服务健康状态
        logger.print_and_log("\n🔍 检查同步服务状态...")
        if not await check_service_health(BASE_URL, logger):
            logger.print_and_log("\n❌ 同步服务不可用，测试终止")
            return

        # 获取测试文件
        test_files = get_test_files(TEST_DATA_DIR, MAX_TEST_FILES)
        if not test_files:
            logger.print_and_log("\n❌ 没有找到测试文件")
            return

        logger.print_and_log(f"\n📋 找到 {len(test_files)} 个测试文件，将进行同步压力测试")

        # 初始化监控器和统计器
        monitor = PerformanceMonitor(logger)
        stats_collector = StatisticsCollector(logger)

        # 开始压力测试
        monitor.start_monitoring()
        logger.print_and_log(f"\n🧪 开始并发同步测试 (并发数: {CONCURRENT_TASKS})...")

        async with SyncTaskManager(BASE_URL, logger, CONCURRENT_TASKS, zip_dir_path) as task_manager:
            # 创建信号量控制并发数
            semaphore = asyncio.Semaphore(CONCURRENT_TASKS)

            async def process_single_file(file_path: Path):
                """处理单个文件的完整流程"""
                async with semaphore:
                    monitor.update_concurrent_count(CONCURRENT_TASKS - semaphore._value)
                    return await task_manager.process_file_sync(file_path, WORK_MODE, ENABLE_CLEANING, ENABLE_IMAGE_CAPTION)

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
            'sync_timeout': SYNC_TIMEOUT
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
        logger.print_and_log("\n🎉 同步压力测试完成!")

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

    # 运行同步压力测试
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
