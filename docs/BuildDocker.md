# Docker 镜像打包命令文档
>
王汝嘉

2025-07-07

## 1. 打包
```
# 1. 首先build基底镜像
docker build -f deploy/Dockerfile-pre . -t docclean-pre:20250707-x64

# 2. 修改制品镜像的FROM为docclean-pre:20250707-x64

# 3. build制品镜像
docker build -f deploy/Dockerfile . -t docclean:20250707-x64
```

## 2. 启动环境

### 2.1 启动生产环境
```

# 1. 使用docker-compose-kbase.yaml 启动生产环境
docker-compose -f deploy/docker-compose-kbase.yaml up

# 2. 测试Swagger UI页面
curl http://localhost:28010/docs

# 3. 测试OpenAPI文档
curl http://localhost:28010/opanapi.json

# 4. 停止生产环境
docker-compose -f deploy/docker-compose-kbase.yaml down
```

### 2.2 启动开发环境
```
# 1. 使用doc-dev/docker-compose-kbase.yaml 启动开发环境
docker-compose -f doc-dev/docker-compose-kbase.yaml up

# 2. 进入容器
docker exec -it dev bash

# 3. 启动测试环境
python -m app.application

# 4. 测试Swagger UI页面
curl http://localhost:8025/docs

# 5. 测试OpenAPI文档
curl http://localhost:8025/opanapi.json

# 6. 停止开发环境
docker-compose -f doc-dev/docker-compose-kbase.yaml down
```

```
doc-clean-webserver：生产环境容器，端口28010
dev：开发环境容器，端口8025
```

## 3. OpenAPI 的主要API端点
```
根据OpenAPI文档，主要的API端点包括：

POST /v1/single_cleans - 单个文件清洗（通过路径）
POST /v1/single_file_cleans - 单个文件清洗（通过上传）### 知识底座仅用该接口
GET /v1/multi_cleans - 获取离线目录清洗状态
POST /v1/multi_cleans - 离线目录清洗
POST /v1/platform_multi_cleans - 平台目录清洗
POST /v1/process_content - section评分
POST /v1/compare_documents - 质检前后文档对比
```