#!/usr/bin/env python3
"""
启动异步API服务脚本
"""

import sys
import os
import logging

# 添加项目根目录到Python路径
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def main():
    """启动异步API服务"""
    # 配置日志
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    logger = logging.getLogger(__name__)
    logger.info("正在启动异步API服务...")
    
    try:
        # 导入并启动应用
        from app.async_app import app
        import uvicorn
        
        # 启动服务器
        uvicorn.run(
            app,
            host="0.0.0.0",
            port=8001,
            log_level="info",
            access_log=True
        )
        
    except Exception as e:
        logger.error(f"启动异步API服务失败: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
