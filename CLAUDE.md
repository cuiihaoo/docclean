# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Doc Cleaning is an enterprise-grade asynchronous document processing system that processes PDF, Word, Excel, and other document formats using OCR and rule-based parsing. It uses FastAPI for the API layer, RocketMQ for message queuing, and supports both NAS local storage and Alibaba Cloud OSS for file storage.

## Development Commands

### Environment Setup
```bash
# Create conda environment
conda create -n slowocr python=3.11
conda activate slowocr
pip install -r requirements.txt
```

### Running Services
```bash
# Start API server (port 8001)
python scripts/start_async_api.py

# Start consumer service (processes RocketMQ messages)
python scripts/start_consumer.py

# Start infrastructure services (MySQL, Redis, RocketMQ)
docker-compose -f deploy/docker-compose.yml up -d
```

### Testing
```bash
# Run all unit tests
python scripts/run_tests.py

# Run specific test module
python scripts/run_tests.py -m tests.test_task_manager

# Run with verbose output
python scripts/run_tests.py -v
```

### Database Initialization
```bash
# Development database
python scripts/init_dev_db.py

# Production database
python scripts/init_deploy_db.py
```

## Architecture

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

### Key Components

- **API Layer** (`app/api/`): FastAPI endpoints for async/sync processing and health checks
- **Message Queue** (`app/producers/`, `app/consumers/`): RocketMQ-based async task processing
- **Core Processing** (`app/doc_cleaner/`): Document parsing and cleaning logic
- **Services** (`app/services/`): TaskManager, RedisService, FileStorageService
- **Models** (`app/models/`): SQLAlchemy ORM models for MySQL
- **OCR Processing** (`app/olmocr/`): OCR model integration

### Configuration

Configuration is managed via `app/config.py` using Pydantic BaseSettings. Environment variables are loaded from `.env` files in this order:
1. `.env.client` (client mode - external RocketMQ)
2. `.env` (default)

Key environment files:
- `.env` - Development environment
- `.env.deploy` - Production environment
- `.env.client` - Development client mode
- `.env.client.deploy` - Production client mode

### Work Modes

- **rule** - Rule-based parsing (default)
- **ocr** - OCR recognition mode
- **auto** - Automatic selection

### Storage Types

- **nas** - Local file storage (returns ZIP file stream)
- **oss** - Alibaba Cloud OSS (returns JSON path response)

## Code Patterns

### Unified Response Format
All API endpoints use `UnifiedResponse` from `app/schemas/unified_response.py`:
```python
return UnifiedResponse.success(data={"task_id": task_id})
return UnifiedResponse.error(code=400, message="Invalid input")
```

### Service Initialization
Services use init/get pattern with global instances:
```python
# Initialization (in async_app.py lifespan)
init_redis_service(host, port, db, password)
init_file_storage_service(config=settings)

# Usage (in endpoints/services)
from app.services.redis_service import get_redis_service
redis_service = get_redis_service()
```

### Task Status Values
- 0: pending
- 1: processing
- 2: completed
- 3: failed
- 4: timeout

### Timeout Calculation
Timeouts are calculated based on `default_task_timeout` via `Settings.calculate_timeouts()`:
- `consumer_lock_timeout` = task_timeout + 60s
- `pdf_pool_timeout` = task_timeout - 120s (min 180s)
- `task_cache_ttl` = task_timeout * 2 (min 24h)

## Supported Document Formats

- **Documents**: PDF, DOC, DOCX, TXT, MD, RTF, ODT
- **Spreadsheets**: XLS, XLSX, CSV
- **Images**: JPG, JPEG, PNG
- **Others**: OFD

## Dependencies

- LibreOffice binary required for Office document conversion (config: `LIBREOFFICE_BIN`)
- Python 3.11+
- MySQL 8.0+, Redis 4.0+, RocketMQ 3.14+
