# Doc Cleaning - 异步文档处理系统

[![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.104+-green.svg)](https://fastapi.tiangolo.com)
[![Docker](https://img.shields.io/badge/Docker-Ready-blue.svg)](https://docker.com)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

企业级异步文档处理系统，支持PDF、Word、Excel、TXT等多种格式的智能解析和清洗。

## ✨ 核心特性

- 🚀 **异步处理** - 基于RocketMQ的高性能消息队列架构
- 📄 **多格式支持** - PDF、Word、Excel、TXT、Markdown等格式
- 🧠 **智能解析** - 支持规则解析、OCR识别、自动模式
- 🗄️ **双模式存储** - 支持NAS本地存储和OSS云存储
- 🔧 **灵活配置** - 支持解析+清洗或仅解析模式
- 📊 **实时监控** - 完整的健康检查和任务状态追踪
- 🐳 **容器化部署** - Docker支持，一键部署
- 🔄 **高可用性** - 自动重试、超时处理、错误恢复

## 🏗️ 系统架构

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   FastAPI Web   │    │   RocketMQ      │    │  Worker Pool    │
│     Server      │───▶│  Message Queue  │───▶│   Consumers     │
└─────────────────┘    └─────────────────┘    └─────────────────┘
         │                       │                       │
         ▼                       ▼                       ▼
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│     MySQL       │    │     Redis       │    │  File Storage   │
│   Database      │    │     Cache       │    │   (NAS/OSS)     │
└─────────────────┘    └─────────────────┘    └─────────────────┘
```

## 🚀 快速开始

### 环境要求

- Python 3.11+
- Docker & Docker Compose
- MySQL 8.0+
- Redis 4.0+
- RocketMQ 3.14+

### 安装部署

#### 🔧 环境变量配置

本项目完全支持通过环境变量进行配置，满足 Docker Compose、Kubernetes 和云平台部署要求。

**配置文件说明：**
- `.env` - 开发环境配置
- `.env.deploy` - 生产环境配置
- `.env.client` - 开发环境客户端模式配置（连接外部RocketMQ）
- `.env.client.deploy` - 生产环境客户端模式配置（连接外部RocketMQ）

**快速配置：**
```bash
# 编辑生产环境配置文件，填入实际值
vim .env.deploy

# 编辑开发环境配置文件
vim .env
```

**必须配置的环境变量：**
- `MYSQL_PASSWORD` - MySQL数据库密码
- `MYSQL_DATABASE` - 数据库名称
- `OCR_MODEL_URL` - OCR模型服务地址

详细配置说明请参考：[环境变量配置指南](docs/Environment_Variables_Guide.md)

1. **克隆项目**
```bash
git clone <repository-url>
cd doc_cleaning
```

2. **环境配置**
```bash
# 创建conda环境
conda create -n slowocr python=3.11
conda activate slowocr

# 安装依赖
pip install -r requirements.txt
```

3. **启动服务**
```bash
# 启动基础服务 (MySQL, Redis, RocketMQ)
docker-compose -f deploy/docker-compose.yml up -d

# 启动API服务
python scripts/start_async_api.py

# 启动消费者服务
python scripts/start_consumer.py
```

4. **验证部署**
```bash
# 检查服务状态
python test_docs/check_services.py

# 运行快速测试
python test_docs/quick_test.py
```

## 📖 API 使用指南

### 统一响应格式 (v2.1)

所有API端点使用统一的响应格式：

```json
{
  "code": 200,
  "message": "操作成功",
  "data": {
    // 业务数据
  }
}
```

### 1. 提交处理任务

**POST** `/v1/async/submit`

```bash
curl -X POST "http://localhost:8001/v1/async/submit" \
  -F "file=@document.pdf" \
  -F "work_mode=rule" \
  -F "enable_cleaning=false"
```

**响应示例:**
```json
{
  "code": 200,
  "message": "任务提交成功",
  "data": {
    "task_id": "550e8400-e29b-41d4-a716-446655440000"
  }
}
```

### 2. 查询任务状态

**GET** `/v1/async/status/{task_id}`

```bash
curl "http://localhost:8001/v1/async/status/550e8400-e29b-41d4-a716-446655440000"
```

**响应示例:**
```json
{
  "code": 200,
  "message": "查询成功",
  "data": {
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "filename": "document.pdf",
    "status": 2,
    "progress": 100,
    "message": "处理完成",
    "result_file_path": "550e8400-e29b-41d4-a716-446655440000/result.zip",
    "created_at": "2025-07-20T10:00:00",
    "completed_at": "2025-07-20T10:02:45",
    "status_name": "completed"
  }
}
```

### 3. 下载处理结果

**GET** `/v1/async/download/{task_id}`

```bash
curl -O "http://localhost:8001/v1/async/download/550e8400-e29b-41d4-a716-446655440000"
```

### 4. 健康检查

**GET** `/health/`

```bash
curl "http://localhost:8001/health/"
```

**响应示例:**
```json
{
  "code": 200,
  "message": "健康检查完成",
  "data": {
    "status": "healthy",
    "checks": {
      "database": {"status": "healthy", "response_time": 0.05},
      "file_storage": {"status": "healthy", "response_time": 0.02},
      "system_resources": {"status": "healthy", "response_time": 0.01}
    }
  }
}
```

## 🔧 配置参数

### 工作模式 (work_mode)

- **rule** - 规则解析模式（默认）
- **ocr** - OCR识别模式
- **auto** - 自动选择模式

### 清洗选项 (enable_cleaning)

- **false** - 仅解析，不清洗（默认）
- **true** - 解析+清洗

### 存储模式 (STORAGE_TYPE)

- **nas** - NAS本地存储（默认）
  - 下载返回ZIP文件流
  - 适合本地部署、高性能IO
- **oss** - OSS云存储
  - 下载返回JSON路径响应
  - 适合云部署、分布式存储

### 支持格式

- **文档**: PDF, DOC, DOCX, TXT, MD
- **表格**: XLS, XLSX, CSV
- **其他**: RTF, ODT

## 🧪 测试

```bash
# 运行所有测试
python scripts/run_all_tests.py

# API功能测试
python test_docs/api_tests/test_async_api.py

# 压力测试
python test_docs/pressure_tests/async_pressure_test.py

# 集成测试
python test_docs/integration_tests/test_integration.py
```

## 📊 监控指标

- **任务状态**: pending(0), processing(1), completed(2), failed(3), timeout(4)
- **处理进度**: 0-100%
- **系统健康**: 数据库、缓存、文件存储、系统资源
- **性能指标**: 响应时间、吞吐量、错误率

## 🔗 相关文档

- [异步API设计文档](docs/Async_API_Design.md)
- [数据库设计文档](docs/Database_Sync_Design.md)
- [架构设计文档](docs/Architecture_Design.md)
- [测试文档](test_docs/README.md)

## 📝 版本历史

### v2.1 (2025-07-20)
- ✨ 统一API响应格式
- 🔧 简化异常处理系统
- 📈 提升系统稳定性 (97.2%测试通过率)
- 🚀 优化性能和维护性

### v2.0 (2025-01-13)
- 🎉 初始异步版本发布
- 🏗️ RocketMQ消息队列架构
- 📊 完整的监控和健康检查

## 📄 许可证

MIT License - 详见 [LICENSE](LICENSE) 文件

## 🤝 贡献

欢迎提交 Issue 和 Pull Request！

---

**系统状态**: 🎯 **生产就绪** | **测试覆盖率**: 97.2% | **企业级异步API系统**
