"""
异步API应用程序
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.async_endpoints import router as async_router
from app.api.sync_endpoints import router as sync_router
from app.api.health import router as health_router
from app.services.task_manager import TaskManager
from app.services.redis_service import init_redis_service
from app.services.file_storage_service import init_file_storage_service
from app.services.temp_path_service import init_temp_path_service
from app.producers.task_producer import init_task_producer
from app.schemas.unified_response import UnifiedResponse
from app.config import settings

from app.core.logger import logger

@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用程序生命周期管理"""
    # 启动时初始化服务
    logger.info("正在初始化异步API服务...")
    
    try:
        # 初始化Redis服务
        logger.info(f"正在初始化Redis服务: {settings.redis_host}:{settings.redis_port}")
        init_redis_service(
            host=settings.redis_host,
            port=settings.redis_port,
            db=settings.redis_db,
            password=settings.redis_password
        )
        logger.info("Redis服务初始化完成")

        # 在Redis服务初始化后注册健康检查
        from app.health.health_checker import health_checker, redis_health_check
        health_checker.register_check("redis", redis_health_check, interval=30.0)
        logger.info("健康检查注册完成")

        # 初始化统一临时路径服务
        logger.info(f"正在初始化统一临时路径服务: {settings.unified_temp_path}")
        init_temp_path_service(settings.unified_temp_path)
        logger.info("统一临时路径服务初始化完成")

        # 初始化文件存储服务
        logger.info(f"正在初始化文件存储服务: {settings.storage_type}")
        init_file_storage_service(config=settings)
        logger.info(f"文件存储服务初始化完成: {settings.storage_type}")

        # 初始化任务生产者
        init_task_producer(
            name_server=settings.rocketmq_name_server,
            producer_group=settings.rocketmq_producer_group,
            access_key=settings.rocketmq_access_key,
            secret_key=settings.rocketmq_secret_key,
            auth_channel=settings.rocketmq_auth_channel
        )
        logger.info("任务生产者初始化完成")
        
        logger.info("异步API服务初始化完成")
        
    except Exception as e:
        logger.error(f"服务初始化失败: {e}")
        raise e
    
    yield
    
    # 关闭时清理资源
    logger.info("正在关闭异步API服务...")
    
    try:
        # 关闭生产者
        from app.producers.task_producer import get_task_producer
        producer = get_task_producer()
        producer.shutdown()
        logger.info("任务生产者关闭完成")
        
    except Exception as e:
        logger.error(f"服务关闭失败: {e}")
    
    logger.info("异步API服务关闭完成")

def create_async_app() -> FastAPI:
    """创建异步API应用程序"""
    
    app = FastAPI(
        title="文档清洗异步API",
        description="基于RocketMQ的异步文档处理API",
        version="2.0.0",
        lifespan=lifespan
    )
    
    # 添加CORS中间件
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],  # 生产环境应该限制具体域名
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    # 注册路由
    app.include_router(async_router)
    app.include_router(sync_router)
    app.include_router(health_router)
    
    # 全局异常处理器
    @app.exception_handler(HTTPException)
    async def http_exception_handler(request, exc):
        """HTTP异常处理器 - 使用统一响应格式"""
        return JSONResponse(
            status_code=exc.status_code,
            content=UnifiedResponse.error(
                code=exc.status_code,
                message=str(exc.detail)
            )
        )

    @app.exception_handler(Exception)
    async def general_exception_handler(request, exc):
        """通用异常处理器 - 使用统一响应格式"""
        logger.error(f"未处理的异常: {exc}")
        return JSONResponse(
            status_code=500,
            content=UnifiedResponse.error(
                code=500,
                message="服务器内部错误"
            )
        )
    

    
    # API信息端点
    @app.get("/info", tags=["系统信息"])
    async def get_info():
        """获取API信息"""
        try:
            from app.services.file_storage_service import get_file_storage_service
            file_service = get_file_storage_service()
            storage_stats = file_service.get_storage_stats()
            
            return UnifiedResponse.success({
                "api_version": "2.0.0",
                "supported_formats": ["pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "txt", "md", "jpg", "jpeg", "png", "ofd"],
                "work_modes": ["rule", "ocr", "auto"],
                "max_file_size_mb": settings.max_file_size // (1024 * 1024),
                "storage_stats": storage_stats
            })
            
        except Exception as e:
            logger.error(f"获取API信息失败: {e}")
            return JSONResponse(
                status_code=500,
                content=UnifiedResponse.error(
                    code=500,
                    message="无法获取API信息"
                )
            )
    
    return app

# 创建应用实例
app = create_async_app()

if __name__ == "__main__":
    import uvicorn
    
    # 配置日志
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # 启动服务器
    uvicorn.run(
        "app.async_app:app",
        host="0.0.0.0",
        port=8001,
        reload=True,
        log_level="info"
    )
