# 异步文件清洗接口压力测试文档

本文档提供了异步文件清洗接口的完整压力测试工具，支持并发任务管理、实时性能监控和详细统计分析。

## 📁 测试工具文件

| 文件 | 描述 |
|------|------|
| `async_pressure_test.py` | 异步压力测试脚本 |
| `async_pressure_test.md` | 本测试文档 |

## 接口概述

**异步接口流程**:
1. **提交任务**: `POST /api/v1/async/submit` → 返回 task_id
2. **查询状态**: `GET /api/v1/async/status/{task_id}` → 轮询任务状态
3. **下载结果**: `GET /api/v1/async/download/{task_id}` → 获取处理结果

**支持的文件格式**: pdf, doc, docx, wps, ofd, md, txt, ppt, pptx, xlsx, jpg, jpeg, png

## 压力测试特性

### 🚀 核心功能
- **并发任务管理**: 支持配置并发数，批量提交和监控任务
- **智能状态轮询**: 自适应轮询间隔，实时监控任务进度
- **性能统计分析**: 详细的时间统计、吞吐量分析、错误分类
- **实时进度展示**: 动态显示测试进度、并发状态、处理速度
- **完整生命周期**: 覆盖任务提交→状态监控→结果下载的完整流程

### 📊 统计指标
- **基础指标**: 成功率、失败率、总任务数、测试耗时
- **时间统计**: 提交时间、处理时间、下载时间、总耗时
- **并发统计**: 峰值并发数、实际并发数、吞吐量
- **文件类型**: 按文件扩展名分类的处理时间统计
- **错误分析**: 错误类型分类、失败原因统计

## 测试环境配置

### 服务地址
- **默认地址**: http://127.0.0.1:8001
- **可配置**: 支持通过命令行参数指定

### 测试数据路径
```
/data/doc_cleaning/dev-data/test_full_data/
```

### 默认配置
```python
CONCURRENT_TASKS = 5        # 并发任务数
MAX_TEST_FILES = 20         # 最大测试文件数
POLL_INTERVAL = 2           # 状态轮询间隔(秒)
TASK_TIMEOUT = 600          # 单任务超时时间(秒)
WORK_MODE = "auto"          # 工作模式
ENABLE_CLEANING = False     # 清洗模式
```

## 使用方法

### 基本使用

```bash
# 使用默认配置（5个并发，auto模式，禁用清洗）
python test_docs/async_pressure_test.py

# 指定并发数
python test_docs/async_pressure_test.py --concurrent 10

# 指定工作模式
python test_docs/async_pressure_test.py --mode rule
python test_docs/async_pressure_test.py --mode ocr
python test_docs/async_pressure_test.py --mode auto

# 启用清洗模式
python test_docs/async_pressure_test.py --enable-cleaning

# 指定测试文件数量
python test_docs/async_pressure_test.py --max-files 50

# 指定服务地址
python test_docs/async_pressure_test.py --url http://localhost:8080
```

### 高级配置

```bash
# 完整配置示例
python test_docs/async_pressure_test.py \
  --concurrent 8 \
  --mode auto \
  --enable-cleaning \
  --max-files 30 \
  --url http://127.0.0.1:8001 \
  --poll-interval 3 \
  --task-timeout 900

# 查看所有选项
python test_docs/async_pressure_test.py --help
```

## 命令行参数

| 参数 | 短参数 | 默认值 | 描述 |
|------|--------|--------|------|
| `--concurrent` | `-c` | 5 | 并发任务数 |
| `--mode` | `-m` | auto | 工作模式 (rule/ocr/auto) |
| `--enable-cleaning` | - | False | 启用清洗模式 |
| `--max-files` | `-n` | 20 | 最大测试文件数 |
| `--url` | `-u` | http://127.0.0.1:8001 | 服务地址 |
| `--test-dir` | `-d` | /data/doc_cleaning/dev-data/test_full_data | 测试数据目录 |
| `--output-dir` | `-o` | ./test_results | 结果保存目录 |
| `--poll-interval` | `-p` | 2 | 状态轮询间隔(秒) |
| `--task-timeout` | `-t` | 600 | 单任务超时时间(秒) |

## 测试结果

### 文件组织结构

```
test_results/
└── async_pressure_test_auto_c5_20250117_1430/    # 会话目录
    ├── async_pressure_test_auto_c5.json          # JSON格式测试报告
    ├── test_console_log.txt                      # 控制台输出日志
    └── zip_files/                                # ZIP结果文件目录（可选）
```

### 会话目录命名规则
`async_pressure_test_{工作模式}_c{并发数}_{日期}_{时间}/`

### 测试报告格式

```json
{
  "test_info": {
    "timestamp": "2025-01-17 14:30:00",
    "base_url": "http://127.0.0.1:8001",
    "work_mode": "auto",
    "enable_cleaning": false,
    "concurrent_tasks": 5,
    "total_files": 20,
    "test_duration": "125.3s"
  },
  "performance_summary": {
    "total_tasks": 20,
    "successful_tasks": 18,
    "failed_tasks": 2,
    "success_rate": "90.0%",
    "peak_concurrent": 5,
    "throughput_per_minute": 8.6,
    "avg_submit_time": 0.245,
    "avg_processing_time": 45.2,
    "avg_download_time": 0.156,
    "avg_total_time": 45.6,
    "min_total_time": 12.3,
    "max_total_time": 89.7
  },
  "file_type_stats": {
    ".pdf": {"count": 15, "avg_time": 52.1},
    ".docx": {"count": 3, "avg_time": 18.5}
  },
  "error_stats": {
    "PROCESSING_FAILED": 1,
    "TIMEOUT": 1
  },
  "detailed_results": [...]
}
```

## 实时监控

### 进度显示
```
📊 进度: 65.0% | 活跃: 3 | 完成: 10 | 失败: 1 | 吞吐量: 8.5/min | 用时: 78s
```

### 控制台输出示例
```
🚀 开始异步接口压力测试
📍 服务地址: http://127.0.0.1:8001
📂 测试数据目录: /data/doc_cleaning/dev-data/test_full_data
🔧 工作模式: auto
⚡ 并发任务数: 5
📊 最大测试文件数: 20

🔍 检查异步服务状态...
✅ 异步服务状态正常

📋 找到 20 个测试文件，将进行压力测试

🧪 开始并发压力测试 (并发数: 5)...
📊 进度: 100.0% | 活跃: 0 | 完成: 18 | 失败: 2 | 吞吐量: 8.6/min | 用时: 125s

📊 异步压力测试总结
================================================================================
总任务数: 20
成功数: 18 ✅
失败数: 2 ❌
成功率: 90.0%
峰值并发: 5
测试耗时: 125.3s
处理吞吐量: 8.64 任务/分钟

⏱️  时间统计:
   平均提交时间: 0.245s
   平均处理时间: 45.20s
   平均下载时间: 0.156s
   平均总时间: 45.60s
   最短总时间: 12.30s
   最长总时间: 89.70s

📁 按文件类型统计:
   .pdf: 平均 52.10s (15个文件)
   .docx: 平均 18.50s (3个文件)
   .txt: 平均 8.20s (2个文件)

❌ 失败详情:
   PROCESSING_FAILED: 1个任务
   TIMEOUT: 1个任务

🔍 失败任务详情 (前5个):
   1. large_document.pdf: 任务处理超时 (>600s)
   2. corrupted_file.docx: 文件格式错误

📄 详细测试报告已保存到: ./test_results/async_pressure_test_auto_c5_20250117_1430/async_pressure_test_auto_c5.json
📝 控制台日志已保存到: ./test_results/async_pressure_test_auto_c5_20250117_1430/test_console_log.txt
📁 会话目录: ./test_results/async_pressure_test_auto_c5_20250117_1430

🎉 异步压力测试完成!
```

## 性能基准

### 不同并发数的预期性能

| 并发数 | 适用场景 | 预期吞吐量 | 资源占用 |
|--------|----------|------------|----------|
| 1-3 | 轻量测试 | 2-5 任务/分钟 | 低 |
| 5-8 | 标准压力测试 | 6-12 任务/分钟 | 中等 |
| 10-15 | 高压力测试 | 10-20 任务/分钟 | 高 |
| 20+ | 极限测试 | 15-30 任务/分钟 | 很高 |

### 不同工作模式的预期处理时间

| 模式 | 平均处理时间 | 适用场景 |
|------|-------------|----------|
| rule | 10-30秒 | 结构化文档 |
| ocr | 30-120秒 | 图片文档、扫描件 |
| auto | 15-60秒 | 智能选择最佳方式 |

## 故障排查

### 常见问题

1. **服务连接失败**
   ```bash
   # 检查异步服务是否启动
   curl http://127.0.0.1:8001/docs
   
   # 检查端口是否正确
   netstat -tlnp | grep 8001
   ```

2. **任务提交失败**
   - 检查文件格式是否支持
   - 检查文件大小是否超限
   - 检查服务器资源是否充足

3. **任务处理超时**
   - 增加 `--task-timeout` 参数值
   - 减少并发数 `--concurrent`
   - 检查服务器处理能力

4. **内存不足**
   - 减少 `--max-files` 参数值
   - 降低并发数
   - 监控系统资源使用

### 调试模式

```bash
# 单文件测试
python test_docs/async_pressure_test.py --max-files 1 --concurrent 1

# 低并发测试
python test_docs/async_pressure_test.py --concurrent 2 --max-files 5

# 增加轮询频率
python test_docs/async_pressure_test.py --poll-interval 1
```

## 使用建议

1. **首次使用**: 建议先用默认配置测试，确认服务正常
2. **性能测试**: 逐步增加并发数和文件数，观察系统表现
3. **长期测试**: 使用较大的 `--task-timeout` 值，避免误判超时
4. **资源监控**: 同时监控服务器CPU、内存、磁盘使用情况
5. **结果分析**: 重点关注成功率、平均处理时间、错误分类

## 与同步测试的对比

| 特性 | 同步测试 | 异步压力测试 |
|------|----------|-------------|
| 接口类型 | 同步接口 | 异步接口 |
| 并发能力 | 串行处理 | 真正并发 |
| 测试重点 | 功能验证 | 性能压力 |
| 监控粒度 | 文件级别 | 任务级别 |
| 适用场景 | 功能测试 | 压力测试 |

异步压力测试脚本专为高并发场景设计，能够更好地评估系统在压力下的表现！

## 快速验证

### 1. 检查脚本是否正常工作
```bash
# 查看帮助信息
python test_docs/async_pressure_test.py --help

# 测试连接（不启动实际测试）
python test_docs/async_pressure_test.py --max-files 1 --concurrent 1
```

### 2. 依赖安装
如果遇到 `ModuleNotFoundError: No module named 'aiohttp'` 错误：
```bash
pip install aiohttp
```

### 3. 实际使用前的准备
1. **启动异步服务**: 确保异步文件清洗服务在 `http://127.0.0.1:8001` 运行
2. **检查测试数据**: 确认 `/data/doc_cleaning/dev-data/test_full_data/` 目录存在且有测试文件
3. **创建结果目录**: 脚本会自动创建 `./test_results/` 目录

### 4. 推荐的测试流程
```bash
# 第一步：单文件低并发测试
python test_docs/async_pressure_test.py --max-files 1 --concurrent 1

# 第二步：少量文件测试
python test_docs/async_pressure_test.py --max-files 5 --concurrent 2

# 第三步：标准压力测试
python test_docs/async_pressure_test.py --max-files 20 --concurrent 5

# 第四步：高压力测试
python test_docs/async_pressure_test.py --max-files 50 --concurrent 10
```

## 开发完成总结

### ✅ 已实现功能
1. **完整的异步接口测试流程**: 任务提交 → 状态轮询 → 结果下载
2. **并发任务管理**: 支持配置并发数，真正的异步并发处理
3. **实时进度监控**: 动态显示测试进度、活跃任务数、吞吐量等
4. **详细性能统计**: 提交时间、处理时间、下载时间、总耗时等多维度统计
5. **智能错误处理**: 错误分类、重试机制、超时处理
6. **完善的日志系统**: 实时日志记录、会话目录管理
7. **灵活的配置选项**: 支持命令行参数配置所有关键参数
8. **统一的报告格式**: JSON格式的详细测试报告

### 🔧 技术特性
- **异步编程**: 使用 `asyncio` 和 `aiohttp` 实现真正的异步并发
- **线程安全**: 日志记录器支持多线程安全操作
- **资源管理**: 连接池管理、文件句柄管理、内存优化
- **错误恢复**: 网络异常处理、任务超时处理、服务不可用处理

### 📊 融合优势
1. **保留同步脚本优点**: 详细统计、完善日志、会话管理
2. **增强异步特性**: 并发处理、状态轮询、进度监控
3. **专业压力测试**: 吞吐量分析、并发性能评估、瓶颈识别
4. **团队协作友好**: 统一的测试标准、清晰的结果格式

### 📁 最终文件结构
```
test_docs/
├── async_pressure_test.py           # ✅ 异步压力测试脚本
├── async_pressure_test.md           # ✅ 异步压力测试文档
├── single_file_cleans_api_test.py   # ✅ 保留的同步测试脚本
└── single_file_cleans_api_test.md   # ✅ 保留的同步测试文档
```

### 🎯 使用建议
1. **开发阶段**: 使用同步测试脚本进行功能验证
2. **压力测试**: 使用异步压力测试脚本进行性能评估
3. **持续集成**: 两个脚本可以配合使用，覆盖不同的测试场景

**异步压力测试脚本开发完成！** 🎉
