#!/usr/bin/env python3
"""
PDF进程池功能测试脚本
验证进程池的并发处理能力和性能提升效果
"""

import os
import sys
import time
import tempfile
import argparse
import concurrent.futures
from pathlib import Path
from typing import List, Dict, Any
import json

# 添加项目根目录到Python路径
sys.path.insert(0, '/data/doc_cleaning')

from app.workers.pdf_worker import PDFProcessorPool, process_pdf_in_isolated_process
from app.config import settings
from app.doc_cleaner.log import logger


def find_test_pdf_files(test_dir: str, max_files: int = 10) -> List[str]:
    """查找测试PDF文件"""
    test_path = Path(test_dir)
    if not test_path.exists():
        raise FileNotFoundError(f"测试目录不存在: {test_dir}")
    
    pdf_files = list(test_path.glob("**/*.pdf"))
    
    if not pdf_files:
        raise FileNotFoundError(f"测试目录中没有找到PDF文件: {test_dir}")
    
    # 限制文件数量
    pdf_files = pdf_files[:max_files]
    
    logger.info(f"找到 {len(pdf_files)} 个PDF测试文件")
    return [str(f) for f in pdf_files]


def test_single_process_performance(pdf_files: List[str], work_mode: str = "rule", 
                                  enable_cleaning: bool = False) -> Dict[str, Any]:
    """测试单进程处理性能（基准测试）"""
    logger.info("开始单进程性能测试...")
    
    results = []
    total_start_time = time.time()
    
    for i, pdf_file in enumerate(pdf_files):
        logger.info(f"单进程处理文件 {i+1}/{len(pdf_files)}: {Path(pdf_file).name}")
        
        # 创建临时输出目录
        with tempfile.TemporaryDirectory(prefix=f"single_test_{i}_") as temp_dir:
            start_time = time.time()
            
            try:
                result = process_pdf_in_isolated_process(
                    file_path=pdf_file,
                    work_mode=work_mode,
                    enable_cleaning=enable_cleaning,
                    output_dir=temp_dir
                )
                
                duration = time.time() - start_time
                
                if result['status'] == 'success':
                    results.append({
                        'file': Path(pdf_file).name,
                        'duration': duration,
                        'pages': result['pages_processed'],
                        'status': 'success'
                    })
                else:
                    results.append({
                        'file': Path(pdf_file).name,
                        'duration': duration,
                        'error': result['error'],
                        'status': 'failed'
                    })
                    
            except Exception as e:
                duration = time.time() - start_time
                results.append({
                    'file': Path(pdf_file).name,
                    'duration': duration,
                    'error': str(e),
                    'status': 'failed'
                })
    
    total_duration = time.time() - total_start_time
    
    # 统计结果
    successful_results = [r for r in results if r['status'] == 'success']
    failed_results = [r for r in results if r['status'] == 'failed']
    
    return {
        'method': 'single_process',
        'total_files': len(pdf_files),
        'successful_files': len(successful_results),
        'failed_files': len(failed_results),
        'total_duration': total_duration,
        'avg_duration_per_file': total_duration / len(pdf_files) if pdf_files else 0,
        'total_pages': sum(r.get('pages', 0) for r in successful_results),
        'results': results
    }


def test_process_pool_performance(pdf_files: List[str], work_mode: str = "rule", 
                                enable_cleaning: bool = False, max_workers: int = 2) -> Dict[str, Any]:
    """测试进程池处理性能"""
    logger.info(f"开始进程池性能测试 (工作进程数: {max_workers})...")
    
    results = []
    total_start_time = time.time()
    
    with PDFProcessorPool(max_workers=max_workers, maxtasksperchild=10) as pool:
        # 提交所有任务
        futures = []
        temp_dirs = []
        
        for i, pdf_file in enumerate(pdf_files):
            logger.info(f"提交任务 {i+1}/{len(pdf_files)}: {Path(pdf_file).name}")
            
            # 创建临时输出目录
            temp_dir = tempfile.mkdtemp(prefix=f"pool_test_{i}_")
            temp_dirs.append(temp_dir)
            
            try:
                future = pool.pool.apply_async(
                    process_pdf_in_isolated_process,
                    args=(pdf_file, work_mode, enable_cleaning, temp_dir)
                )
                futures.append((future, pdf_file, temp_dir, time.time()))
                
            except Exception as e:
                logger.error(f"提交任务失败: {pdf_file}, 错误: {e}")
                results.append({
                    'file': Path(pdf_file).name,
                    'duration': 0,
                    'error': str(e),
                    'status': 'submit_failed'
                })
        
        # 等待所有任务完成
        for future, pdf_file, temp_dir, submit_time in futures:
            try:
                result = future.get(timeout=300)  # 5分钟超时
                duration = time.time() - submit_time
                
                if result['status'] == 'success':
                    results.append({
                        'file': Path(pdf_file).name,
                        'duration': duration,
                        'pages': result['pages_processed'],
                        'status': 'success'
                    })
                else:
                    results.append({
                        'file': Path(pdf_file).name,
                        'duration': duration,
                        'error': result['error'],
                        'status': 'failed'
                    })
                    
            except Exception as e:
                duration = time.time() - submit_time
                results.append({
                    'file': Path(pdf_file).name,
                    'duration': duration,
                    'error': str(e),
                    'status': 'timeout_or_error'
                })
            
            finally:
                # 清理临时目录
                try:
                    import shutil
                    shutil.rmtree(temp_dir, ignore_errors=True)
                except:
                    pass
    
    total_duration = time.time() - total_start_time
    
    # 统计结果
    successful_results = [r for r in results if r['status'] == 'success']
    failed_results = [r for r in results if r['status'] != 'success']
    
    return {
        'method': 'process_pool',
        'max_workers': max_workers,
        'total_files': len(pdf_files),
        'successful_files': len(successful_results),
        'failed_files': len(failed_results),
        'total_duration': total_duration,
        'avg_duration_per_file': total_duration / len(pdf_files) if pdf_files else 0,
        'total_pages': sum(r.get('pages', 0) for r in successful_results),
        'results': results
    }


def compare_performance(single_result: Dict[str, Any], pool_result: Dict[str, Any]) -> Dict[str, Any]:
    """比较性能结果"""
    if single_result['total_duration'] == 0:
        speedup = float('inf')
    else:
        speedup = single_result['total_duration'] / pool_result['total_duration']
    
    return {
        'speedup': speedup,
        'time_saved': single_result['total_duration'] - pool_result['total_duration'],
        'single_process': {
            'total_duration': single_result['total_duration'],
            'success_rate': single_result['successful_files'] / single_result['total_files'] * 100,
            'avg_duration': single_result['avg_duration_per_file']
        },
        'process_pool': {
            'total_duration': pool_result['total_duration'],
            'success_rate': pool_result['successful_files'] / pool_result['total_files'] * 100,
            'avg_duration': pool_result['avg_duration_per_file'],
            'max_workers': pool_result['max_workers']
        }
    }


def save_test_results(results: Dict[str, Any], output_file: str):
    """保存测试结果到文件"""
    output_path = Path(output_file)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    
    logger.info(f"测试结果已保存到: {output_path}")


def main():
    parser = argparse.ArgumentParser(description="PDF进程池性能测试")
    parser.add_argument("--test-dir", default="/data/doc_cleaning/dev-data/test_paper", 
                       help="测试PDF文件目录")
    parser.add_argument("--max-files", type=int, default=5, help="最大测试文件数量")
    parser.add_argument("--work-mode", default="rule", choices=["rule", "ocr", "auto"], 
                       help="工作模式")
    parser.add_argument("--enable-cleaning", action="store_true", help="启用清理")
    parser.add_argument("--max-workers", type=int, default=2, help="进程池最大工作进程数")
    parser.add_argument("--output", default="test_results/pdf_pool_performance.json", 
                       help="结果输出文件")
    parser.add_argument("--skip-single", action="store_true", help="跳过单进程测试")
    parser.add_argument("--skip-pool", action="store_true", help="跳过进程池测试")
    
    args = parser.parse_args()
    
    try:
        # 查找测试文件
        pdf_files = find_test_pdf_files(args.test_dir, args.max_files)
        
        logger.info(f"开始PDF进程池性能测试")
        logger.info(f"测试文件数量: {len(pdf_files)}")
        logger.info(f"工作模式: {args.work_mode}")
        logger.info(f"启用清理: {args.enable_cleaning}")
        logger.info(f"进程池工作进程数: {args.max_workers}")
        
        test_results = {
            'test_config': {
                'test_dir': args.test_dir,
                'max_files': args.max_files,
                'work_mode': args.work_mode,
                'enable_cleaning': args.enable_cleaning,
                'max_workers': args.max_workers,
                'test_time': time.strftime('%Y-%m-%d %H:%M:%S')
            },
            'test_files': [Path(f).name for f in pdf_files]
        }
        
        # 单进程测试
        if not args.skip_single:
            single_result = test_single_process_performance(pdf_files, args.work_mode, args.enable_cleaning)
            test_results['single_process'] = single_result
        
        # 进程池测试
        if not args.skip_pool:
            pool_result = test_process_pool_performance(pdf_files, args.work_mode, args.enable_cleaning, args.max_workers)
            test_results['process_pool'] = pool_result
        
        # 性能比较
        if not args.skip_single and not args.skip_pool:
            comparison = compare_performance(single_result, pool_result)
            test_results['performance_comparison'] = comparison
            
            logger.info("=" * 60)
            logger.info("性能测试结果:")
            logger.info(f"加速比: {comparison['speedup']:.2f}x")
            logger.info(f"节省时间: {comparison['time_saved']:.2f}s")
            logger.info(f"单进程总耗时: {comparison['single_process']['total_duration']:.2f}s")
            logger.info(f"进程池总耗时: {comparison['process_pool']['total_duration']:.2f}s")
            logger.info(f"单进程成功率: {comparison['single_process']['success_rate']:.1f}%")
            logger.info(f"进程池成功率: {comparison['process_pool']['success_rate']:.1f}%")
        
        # 保存结果
        save_test_results(test_results, args.output)
        
        logger.info("PDF进程池性能测试完成!")
        
    except Exception as e:
        logger.error(f"测试失败: {e}")
        sys.exit(1)


def quick_test():
    """快速测试进程池基本功能"""
    print("🚀 快速测试文档进程池功能...")

    # 测试不同类型的文件
    test_files = [
        "/data/doc_cleaning/dev-data/test_full_data/DL∕T 1192—2020 架空输电线路接续管保护装置.pdf",
        "/data/doc_cleaning/dev-data/test_full_data/国家电网公司突发群体事件处置应急预案.doc"
    ]

    for test_file in test_files:
        if not os.path.exists(test_file):
            print(f"⚠️  测试文件不存在，跳过: {Path(test_file).name}")
            continue

        print(f"📄 测试文件: {Path(test_file).name}")

        # 测试进程池处理
        with tempfile.TemporaryDirectory(prefix="quick_test_") as temp_dir:
            start_time = time.time()

            try:
                result = process_pdf_in_isolated_process(
                    file_path=test_file,
                    work_mode="rule",
                    enable_cleaning=False,
                    output_dir=temp_dir
                )

                duration = time.time() - start_time

                if result['status'] == 'success':
                    print(f"✅ 处理成功!")
                    print(f"   耗时: {duration:.2f}s")
                    print(f"   页数: {result['pages_processed']}")
                    print(f"   输出目录: {temp_dir}")

                    # 检查输出文件
                    output_files = list(Path(temp_dir).glob("*"))
                    print(f"   输出文件: {len(output_files)} 个")
                    for f in output_files:
                        print(f"     - {f.name}")

                else:
                    print(f"❌ 处理失败: {result['error']}")

            except Exception as e:
                print(f"❌ 处理异常: {e}")

        print("-" * 50)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--quick":
        quick_test()
    else:
        main()
