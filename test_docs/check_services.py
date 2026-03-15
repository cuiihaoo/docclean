#!/usr/bin/env python3
"""
服务状态检查脚本
在运行测试前检查所有必要服务的状态
"""

import sys
import os
import subprocess
import logging
from pathlib import Path

# 添加项目根目录到Python路径
project_root = Path(__file__).parent.parent
sys.path.append(str(project_root))

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def check_redis():
    """检查Redis服务状态"""
    logger.info("🔍 检查Redis服务...")
    
    try:
        import redis
        r = redis.Redis(host='localhost', port=6380, db=0)  # 开发环境Redis端口
        r.ping()
        logger.info("✅ Redis服务正常运行")
        return True
    except ImportError:
        logger.error("❌ Redis Python客户端未安装: pip install redis")
        return False
    except Exception as e:
        logger.error(f"❌ Redis服务连接失败: {e}")
        logger.info("💡 启动开发环境Redis容器: docker-compose -f dev/docker-compose.yml up -d redis-dev")
        return False

def check_mysql():
    """检查MySQL服务状态"""
    logger.info("🔍 检查MySQL服务...")

    try:
        import mysql.connector
        # 尝试多种常见的MySQL密码配置
        passwords = ['123456', 'password', 'root', '']

        for password in passwords:
            try:
                # 只检查开发数据库
                conn_dev = mysql.connector.connect(
                    host='localhost',
                    port=3307,  # 开发环境使用3307端口
                    user='root',
                    password=password,
                    database='doc_cleaning_dev'
                )
                conn_dev.close()
                logger.info("✅ 开发数据库 'doc_cleaning_dev' 正常")
                return True

            except mysql.connector.Error as e:
                if e.errno == 1049:  # Database doesn't exist
                    logger.error("❌ 开发数据库 'doc_cleaning_dev' 不存在")
                    logger.info("💡 初始化开发数据库: python scripts/init_dev_db.py")
                    return False
                elif e.errno == 1045:  # Access denied
                    continue  # 尝试下一个密码
                elif e.errno == 2003:  # Can't connect to MySQL server
                    logger.error("❌ 无法连接到MySQL服务")
                    logger.info("💡 启动开发环境MySQL容器: docker-compose -f dev/docker-compose.yml up -d mysql-dev")
                    return False

        logger.error("❌ MySQL认证失败，请检查密码配置")
        return False

    except ImportError:
        logger.error("❌ MySQL Python客户端未安装: pip install mysql-connector-python")
        return False
    except Exception as e:
        logger.error(f"❌ MySQL检查异常: {e}")
        return False

def check_api_service():
    """检查异步API服务状态"""
    logger.info("🔍 检查异步API服务...")

    try:
        import requests

        # 检查异步API服务 (端口8001)
        try:
            response = requests.get('http://localhost:8001/health/', timeout=5)
            if response.status_code == 200:
                logger.info("✅ 异步API服务正常运行 (http://localhost:8001)")

                # 检查健康状态详情
                health_data = response.json()
                # 适配新的统一响应格式
                if health_data.get('code') == 200:
                    data = health_data.get('data', {})
                    # 从data中获取健康状态信息
                    if 'checks' in data:
                        logger.info("   服务健康状态: 正常")
                    else:
                        logger.info("   服务健康状态: 基本正常")
                else:
                    logger.warning(f"   服务健康状态: 异常 (code: {health_data.get('code', '未知')})")

                return True
            else:
                logger.error(f"❌ 异步API服务响应异常: HTTP {response.status_code}")
                return False
        except requests.exceptions.ConnectionError:
            logger.error("❌ 异步API服务未启动")
            logger.info("💡 启动异步API服务: python -m app.async_app")
            return False
        except requests.exceptions.Timeout:
            logger.error("❌ 异步API服务响应超时")
            return False

    except ImportError:
        logger.error("❌ Requests库未安装: pip install requests")
        return False
    except Exception as e:
        logger.error(f"❌ 异步API服务检查异常: {e}")
        return False

def check_test_data():
    """检查测试数据"""
    logger.info("🔍 检查测试数据...")
    
    test_data_dir = Path("/data/doc_cleaning/dev-data/test_full_data")
    
    if not test_data_dir.exists():
        logger.error(f"❌ 测试数据目录不存在: {test_data_dir}")
        logger.info("💡 请联系管理员获取测试数据")
        return False
    
    # 检查是否有测试文件
    test_files = list(test_data_dir.glob("*"))
    if not test_files:
        logger.error("❌ 测试数据目录为空")
        return False
    
    # 统计文件类型
    file_types = {}
    for file_path in test_files:
        if file_path.is_file():
            ext = file_path.suffix.lower()
            file_types[ext] = file_types.get(ext, 0) + 1
    
    logger.info(f"✅ 测试数据正常 ({len(test_files)} 个文件)")
    logger.info(f"   文件类型分布: {dict(file_types)}")
    return True

def check_rocketmq():
    """检查RocketMQ服务状态"""
    logger.info("🔍 检查RocketMQ服务...")

    try:
        # 检查RocketMQ Python客户端
        try:
            from rocketmq.client import Producer
            logger.info("   RocketMQ Python客户端已安装")
        except ImportError:
            logger.error("❌ RocketMQ Python客户端未安装")
            logger.info("💡 安装命令: pip install rocketmq-client-python==2.0.0")
            return False

        # 检查NameServer连接
        import socket
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(5)
            result = sock.connect_ex(('localhost', 9877))  # 开发环境端口
            sock.close()

            if result == 0:
                logger.info("   NameServer端口(9877)可访问")
            else:
                logger.error("❌ NameServer端口(9877)不可访问")
                logger.info("💡 启动开发环境RocketMQ: docker-compose -f dev/docker-compose.yml up -d rocketmq-namesrv-dev")
                return False
        except Exception as e:
            logger.error(f"❌ NameServer连接检查失败: {e}")
            return False

        # 检查Broker连接
        try:
            from app.config import settings
            
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(5)
            # 从配置中获取正确的Broker端口
            broker_port = getattr(settings, 'rocketmq_broker_port', 10910)  # 开发环境默认10910
            result = sock.connect_ex(('localhost', broker_port))
            sock.close()

            if result == 0:
                logger.info(f"   Broker端口({broker_port})可访问")
            else:
                logger.error(f"❌ Broker端口({broker_port})不可访问")
                logger.info("💡 启动开发环境RocketMQ: docker-compose -f dev/docker-compose.yml up -d rocketmq-broker-dev")
                return False
        except Exception as e:
            logger.error(f"❌ Broker连接检查失败: {e}")
            return False

        # 尝试创建生产者测试连接
        try:
            producer = Producer('test_producer_group')
            producer.set_name_server_address('localhost:9877')  # 开发环境端口
            producer.start()
            producer.shutdown()
            logger.info("✅ RocketMQ服务连接正常")
            return True
        except Exception as e:
            logger.error(f"❌ RocketMQ生产者连接失败: {e}")
            logger.info("💡 检查RocketMQ服务状态: docker ps | grep rocketmq")
            return False

    except Exception as e:
        logger.error(f"❌ RocketMQ检查异常: {e}")
        return False

def check_python_environment():
    """检查Python环境"""
    logger.info("🔍 检查Python环境...")

    # 检查Python版本
    python_version = sys.version_info
    if python_version.major != 3 or python_version.minor < 8:
        logger.error(f"❌ Python版本过低: {python_version.major}.{python_version.minor}")
        logger.info("💡 需要Python 3.8+")
        return False

    logger.info(f"✅ Python版本正常: {python_version.major}.{python_version.minor}.{python_version.micro}")

    # 检查关键依赖
    required_packages = [
        ('fastapi', 'fastapi'),
        ('uvicorn', 'uvicorn'),
        ('sqlalchemy', 'sqlalchemy'),
        ('redis', 'redis'),
        ('mysql-connector-python', 'mysql.connector'),
        ('requests', 'requests'),
        ('rocketmq-client-python', 'rocketmq.client'),
        ('oss2', 'oss2')  # OSS存储支持
    ]

    missing_packages = []
    for package_name, import_name in required_packages:
        try:
            __import__(import_name)
        except ImportError:
            missing_packages.append(package_name)

    if missing_packages:
        logger.error(f"❌ 缺少依赖包: {missing_packages}")
        logger.info(f"💡 安装命令: pip install {' '.join(missing_packages)}")
        return False

    logger.info("✅ Python依赖包完整")
    return True

def check_docker_services():
    """检查Docker服务状态"""
    logger.info("🔍 检查Docker服务状态...")

    try:
        # 检查Docker是否可用
        result = subprocess.run(['docker', '--version'], capture_output=True, text=True)
        if result.returncode != 0:
            logger.error("❌ Docker未安装或不可用")
            return False

        # 检查容器状态
        result = subprocess.run(['docker', 'ps', '-a'], capture_output=True, text=True)
        mysql_containers = [line for line in result.stdout.split('\n') if 'mysql' in line.lower()]
        redis_containers = [line for line in result.stdout.split('\n') if 'redis' in line.lower()]
        rocketmq_containers = [line for line in result.stdout.split('\n') if 'rocketmq' in line.lower()]

        mysql_running = any('Up' in container for container in mysql_containers)
        redis_running = any('Up' in container for container in redis_containers)
        rocketmq_running = any('Up' in container for container in rocketmq_containers)

        logger.info(f"   MySQL容器: {'✅ 运行中' if mysql_running else '❌ 未运行'}")
        logger.info(f"   Redis容器: {'✅ 运行中' if redis_running else '❌ 未运行'}")
        logger.info(f"   RocketMQ容器: {'✅ 运行中' if rocketmq_running else '❌ 未运行'}")

        if not mysql_running:
            logger.info("💡 启动开发环境MySQL容器: docker-compose -f dev/docker-compose.yml up -d mysql-dev")
        if not redis_running:
            logger.info("💡 启动开发环境Redis容器: docker-compose -f dev/docker-compose.yml up -d redis-dev")
        if not rocketmq_running:
            logger.info("💡 启动开发环境RocketMQ容器: docker-compose -f dev/docker-compose.yml up -d rocketmq-namesrv-dev rocketmq-broker-dev")

        return mysql_running and redis_running and rocketmq_running

    except FileNotFoundError:
        logger.error("❌ Docker命令未找到")
        return False
    except Exception as e:
        logger.error(f"❌ Docker检查异常: {e}")
        return False

def check_storage_service():
    """检查存储服务配置"""
    logger.info("🔍 检查存储服务配置...")

    try:
        # 导入配置
        from app.config import settings

        storage_type = settings.storage_type.lower()
        logger.info(f"   存储类型: {storage_type}")

        if storage_type == "oss":
            # 检查OSS配置
            logger.info("   检查OSS存储配置...")

            required_configs = [
                ('OSS_ENDPOINT', settings.oss_endpoint),
                ('OSS_ACCESS_KEY_ID', settings.oss_access_key_id),
                ('OSS_ACCESS_KEY_SECRET', settings.oss_access_key_secret),
                ('OSS_BUCKET_NAME', settings.oss_bucket_name)
            ]

            missing_configs = []
            for config_name, config_value in required_configs:
                if not config_value:
                    missing_configs.append(config_name)

            if missing_configs:
                logger.error(f"❌ 缺少OSS配置: {missing_configs}")
                logger.info("💡 请在 .env 文件中配置OSS参数")
                return False

            # 测试OSS连接
            try:
                from app.services.file_storage_service import init_file_storage_service, get_file_storage_service
                from app.services.oss_storage_service import OSSStorageService

                init_file_storage_service(config=settings)
                storage_service = get_file_storage_service()

                if isinstance(storage_service, OSSStorageService):
                    if storage_service.oss_client.test_connection():
                        logger.info(f"✅ OSS存储服务连接正常")
                        logger.info(f"   存储桶: {settings.oss_bucket_name}")
                        logger.info(f"   业务目录: {settings.oss_bid}")
                        logger.info(f"   端点: {settings.oss_endpoint}")
                        return True
                    else:
                        logger.error("❌ OSS连接测试失败")
                        logger.info("💡 请检查OSS配置和网络连接")
                        return False
                else:
                    logger.error("❌ OSS存储服务初始化失败")
                    return False

            except Exception as e:
                logger.error(f"❌ OSS存储服务测试失败: {e}")
                return False

        elif storage_type == "nas":
            # 检查NAS配置 - 使用统一临时路径管理
            logger.info("   检查NAS存储配置...")
            
            try:
                from app.services.temp_path_service import init_temp_path_service, get_temp_path_service
                # 初始化统一临时路径服务
                init_temp_path_service(settings.unified_temp_path)
                temp_service = get_temp_path_service()
                
                # 检查统一临时路径
                unified_temp_path = temp_service.base_path
                results_path = unified_temp_path / "results"
                
                # 检查路径是否存在和可写
                for path_name, path_obj in [("统一临时路径", unified_temp_path), ("结果存储路径", results_path)]:
                    if not path_obj.exists():
                        logger.error(f"❌ NAS {path_name}不存在: {path_obj}")
                        logger.info(f"💡 创建目录: mkdir -p {path_obj}")
                        return False

                    if not os.access(path_obj, os.W_OK):
                        logger.error(f"❌ NAS {path_name}权限不足: {path_obj}")
                        logger.info(f"💡 修改权限: chmod 755 {path_obj}")
                        return False

                logger.info(f"✅ NAS存储配置正常")
                logger.info(f"   统一临时路径: {unified_temp_path}")
                logger.info(f"   结果存储路径: {results_path}")
                return True
                
            except Exception as e:
                logger.error(f"❌ NAS存储服务检查异常: {e}")
                return False

        else:
            logger.error(f"❌ 未知的存储类型: {storage_type}")
            logger.info("💡 支持的存储类型: nas, oss")
            return False

    except Exception as e:
        logger.error(f"❌ 存储服务检查异常: {e}")
        return False

def check_file_permissions():
    """检查文件权限"""
    logger.info("🔍 检查文件权限...")

    # 检查项目目录权限
    project_dir = Path("/data/doc_cleaning")
    if not os.access(project_dir, os.R_OK | os.W_OK):
        logger.error(f"❌ 项目目录权限不足: {project_dir}")
        logger.info("💡 修改权限: chmod -R 755 /data/doc_cleaning")
        return False

    # 检查临时目录
    temp_dirs = ["/tmp", "/var/tmp"]
    for temp_dir in temp_dirs:
        if Path(temp_dir).exists() and not os.access(temp_dir, os.W_OK):
            logger.error(f"❌ 临时目录权限不足: {temp_dir}")
            return False

    logger.info("✅ 文件权限正常")
    return True

def main():
    """主函数"""
    logger.info("🚀 开始检查测试环境")
    logger.info("=" * 60)

    checks = [
        ("Python环境", check_python_environment),
        ("文件权限", check_file_permissions),
        ("存储服务", check_storage_service),
        ("Docker服务", check_docker_services),
        ("Redis服务", check_redis),
        ("MySQL服务", check_mysql),
        ("RocketMQ服务", check_rocketmq),
        ("API服务", check_api_service),
        ("测试数据", check_test_data)
    ]
    
    results = []
    for check_name, check_func in checks:
        logger.info(f"\n🔍 {check_name}")
        try:
            result = check_func()
            results.append((check_name, result))
        except Exception as e:
            logger.error(f"❌ {check_name}检查异常: {e}")
            results.append((check_name, False))
    
    # 输出检查结果
    logger.info("\n" + "=" * 60)
    logger.info("📊 环境检查结果:")
    
    passed = 0
    total = len(results)
    
    for check_name, result in results:
        status = "✅ 正常" if result else "❌ 异常"
        logger.info(f"   {status} {check_name}")
        if result:
            passed += 1
    
    success_rate = (passed / total * 100) if total > 0 else 0
    logger.info(f"\n🎯 环境就绪率: {success_rate:.1f}% ({passed}/{total})")
    
    if success_rate == 100:
        logger.info("🎉 环境检查全部通过，可以运行所有测试!")
    elif success_rate >= 80:
        logger.info("⚠️  环境基本就绪，部分测试可能失败")
    else:
        logger.error("❌ 环境问题较多，建议先解决上述问题")
    
    # 给出测试建议
    logger.info("\n📋 测试建议:")
    if passed >= 2:  # Python环境和文件权限正常
        logger.info("   ✅ 可以运行: python test_docs/quick_test.py")
    if passed >= 6:  # 包含Docker、数据库、Redis和RocketMQ
        logger.info("   ✅ 可以运行: python scripts/run_tests.py")
    if passed == 8:  # 全部服务正常
        logger.info("   ✅ 可以运行: python scripts/run_all_tests.py")
    
    return success_rate >= 80

if __name__ == "__main__":
    success = main()
    if not success:
        sys.exit(1)
