"""
文件存储服务单元测试
支持NAS和OSS存储工厂模式测试
"""

import unittest
import tempfile
import uuid
import asyncio
from pathlib import Path
from unittest.mock import Mock, patch

from app.services.file_storage_service import FileStorageService, create_storage_service
from app.services.temp_path_service import init_temp_path_service
from app.config import Settings


class MockUploadFile:
    """模拟UploadFile对象"""
    def __init__(self, filename: str, content: bytes, size: int = None):
        self.filename = filename
        self.content = content
        self.size = size or len(content)
        
    async def read(self) -> bytes:
        return self.content


class TestFileStorageService(unittest.TestCase):
    """文件存储服务测试类"""
    
    def setUp(self):
        """测试前准备"""
        # 使用临时目录进行测试
        self.temp_dir = tempfile.mkdtemp()
        self.unified_temp = Path(self.temp_dir) / "unified-temp"

        # 初始化统一临时路径服务
        init_temp_path_service(str(self.unified_temp))

        self.file_service = FileStorageService()
        
        # 测试数据
        self.test_task_id = str(uuid.uuid4())
        self.test_filename = "test_document.pdf"
        self.test_content = b"This is test PDF content"
    
    def tearDown(self):
        """测试后清理"""
        import shutil
        shutil.rmtree(self.temp_dir, ignore_errors=True)
    
    def test_validate_file_success(self):
        """测试文件验证成功"""
        mock_file = MockUploadFile(self.test_filename, self.test_content)
        
        is_valid, message = self.file_service.validate_file(mock_file)
        
        self.assertTrue(is_valid)
        self.assertEqual(message, "文件验证通过")
    
    def test_validate_file_invalid_extension(self):
        """测试无效文件扩展名"""
        mock_file = MockUploadFile("test.xyz", self.test_content)
        
        is_valid, message = self.file_service.validate_file(mock_file)
        
        self.assertFalse(is_valid)
        self.assertIn("不支持的文件格式", message)
    
    def test_validate_file_empty_filename(self):
        """测试空文件名"""
        mock_file = MockUploadFile("", self.test_content)
        
        is_valid, message = self.file_service.validate_file(mock_file)
        
        self.assertFalse(is_valid)
        self.assertEqual(message, "文件名不能为空")
    
    def test_validate_file_too_large(self):
        """测试文件过大"""
        large_size = 200 * 1024 * 1024  # 200MB
        mock_file = MockUploadFile(self.test_filename, self.test_content, large_size)
        
        is_valid, message = self.file_service.validate_file(mock_file)
        
        self.assertFalse(is_valid)
        self.assertIn("文件过大", message)
    
    def test_save_temp_file(self):
        """测试保存临时文件"""
        async def run_test():
            mock_file = MockUploadFile(self.test_filename, self.test_content)

            temp_file_path = await self.file_service.save_temp_file(mock_file, self.test_task_id)

            # 验证文件存在
            self.assertTrue(Path(temp_file_path).exists())

            # 验证文件内容
            with open(temp_file_path, 'rb') as f:
                content = f.read()
            self.assertEqual(content, self.test_content)

            # 验证路径结构
            self.assertIn(self.test_task_id, temp_file_path)
            # 验证文件名使用task_id + 扩展名的格式（而不是原始文件名）
            expected_filename = f"{self.test_task_id}.pdf"
            self.assertIn(expected_filename, temp_file_path)
            # 验证路径以正确的文件名结尾
            self.assertTrue(temp_file_path.endswith(expected_filename))

        asyncio.run(run_test())
    
    def test_save_result_zip(self):
        """测试保存结果ZIP文件"""
        # 创建测试结果目录
        result_dir = Path(self.temp_dir) / "test_result"
        result_dir.mkdir(parents=True)
        
        # 创建测试文件
        (result_dir / "result.json").write_text('{"status": "success"}')
        (result_dir / "content.txt").write_text("Test content")
        
        # 创建子目录
        images_dir = result_dir / "images"
        images_dir.mkdir()
        (images_dir / "image1.png").write_bytes(b"fake image data")
        
        # 保存ZIP文件
        zip_path = self.file_service.save_result_zip(
            self.test_task_id, result_dir, self.test_filename
        )
        
        # 验证ZIP文件存在
        full_zip_path = self.nas_base / zip_path
        self.assertTrue(full_zip_path.exists())
        
        # 验证ZIP文件内容
        import zipfile
        with zipfile.ZipFile(full_zip_path, 'r') as zipf:
            file_list = zipf.namelist()
            self.assertIn("result.json", file_list)
            self.assertIn("content.txt", file_list)
            self.assertIn("images/image1.png", file_list)
    
    def test_get_result_file_info(self):
        """测试获取结果文件信息"""
        # 创建测试文件
        test_file = self.nas_base / "test_file.zip"
        test_file.parent.mkdir(parents=True, exist_ok=True)
        test_file.write_bytes(b"test zip content")
        
        relative_path = "test_file.zip"
        
        # 获取文件信息
        file_info = self.file_service.get_result_file_info(relative_path)
        
        self.assertIsNotNone(file_info)
        self.assertTrue(file_info['exists'])
        self.assertEqual(file_info['size'], len(b"test zip content"))
        self.assertIn('created_time', file_info)
        self.assertIn('modified_time', file_info)
    
    def test_get_result_file_info_not_found(self):
        """测试获取不存在文件的信息"""
        file_info = self.file_service.get_result_file_info("nonexistent.zip")
        
        self.assertIsNone(file_info)
    
    def test_cleanup_temp_files(self):
        """测试清理临时文件"""
        # 创建临时文件
        task_temp_dir = self.nas_temp / self.test_task_id
        task_temp_dir.mkdir(parents=True)
        (task_temp_dir / "temp_file.pdf").write_bytes(self.test_content)
        
        # 验证文件存在
        self.assertTrue(task_temp_dir.exists())
        
        # 清理临时文件
        self.file_service.cleanup_temp_files(self.test_task_id)
        
        # 验证文件被删除
        self.assertFalse(task_temp_dir.exists())
    
    def test_cleanup_expired_results(self):
        """测试清理过期结果"""
        # 创建测试结果目录
        task_result_dir = self.nas_base / self.test_task_id
        task_result_dir.mkdir(parents=True)
        (task_result_dir / "result.zip").write_bytes(b"test result")
        
        # 验证目录存在
        self.assertTrue(task_result_dir.exists())
        
        # 清理过期结果（设置0天，立即清理）
        deleted_count = self.file_service.cleanup_expired_results(days=0)
        
        # 验证目录被删除
        self.assertFalse(task_result_dir.exists())
        self.assertGreaterEqual(deleted_count, 1)
    
    def test_get_storage_stats(self):
        """测试获取存储统计"""
        # 创建一些测试文件
        task_dir = self.nas_base / self.test_task_id
        task_dir.mkdir(parents=True)
        (task_dir / "result.zip").write_bytes(b"test result data")
        
        temp_task_dir = self.nas_temp / self.test_task_id
        temp_task_dir.mkdir(parents=True)
        (temp_task_dir / "temp.pdf").write_bytes(b"temp data")
        
        # 获取统计信息
        stats = self.file_service.get_storage_stats()
        
        self.assertIsInstance(stats, dict)
        self.assertIn('result_storage', stats)
        self.assertIn('temp_storage', stats)
        self.assertIn('total_size_mb', stats)
        
        # 验证统计数据
        self.assertGreater(stats['result_storage']['size_bytes'], 0)
        self.assertGreater(stats['temp_storage']['size_bytes'], 0)
        self.assertEqual(stats['result_storage']['task_count'], 1)
        self.assertEqual(stats['temp_storage']['task_count'], 1)
    
    def test_list_task_files(self):
        """测试列出任务文件"""
        # 创建结果文件
        result_dir = self.nas_base / self.test_task_id
        result_dir.mkdir(parents=True)
        (result_dir / "result.zip").write_bytes(b"result data")
        
        # 创建临时文件
        temp_dir = self.nas_temp / self.test_task_id
        temp_dir.mkdir(parents=True)
        (temp_dir / "temp.pdf").write_bytes(b"temp data")
        
        # 列出文件
        files = self.file_service.list_task_files(self.test_task_id)
        
        self.assertIsInstance(files, list)
        self.assertEqual(len(files), 2)
        
        # 验证文件信息
        file_types = [f['type'] for f in files]
        self.assertIn('result', file_types)
        self.assertIn('temp', file_types)
        
        for file_info in files:
            self.assertIn('name', file_info)
            self.assertIn('size', file_info)
            self.assertIn('path', file_info)
            self.assertIn('created_time', file_info)


class TestStorageServiceFactory(unittest.TestCase):
    """存储服务工厂测试类"""

    def test_create_nas_storage_service(self):
        """测试创建NAS存储服务"""
        config = Settings(storage_type="nas")
        service = create_storage_service(config)

        self.assertIsInstance(service, FileStorageService)

    @patch('app.services.file_storage_service.OSSStorageService')
    def test_create_oss_storage_service(self, mock_oss_service_class):
        """测试创建OSS存储服务"""
        # 模拟OSS服务类
        mock_oss_instance = Mock()
        mock_oss_service_class.return_value = mock_oss_instance

        config = Settings(
            storage_type="oss",
            oss_endpoint="https://oss-cn-beijing.aliyuncs.com",
            oss_access_key_id="test_key_id",
            oss_access_key_secret="test_key_secret",
            oss_bucket_name="test-bucket",
            oss_bid="test"
        )

        service = create_storage_service(config)

        # 验证OSS服务被正确创建
        mock_oss_service_class.assert_called_once_with(
            endpoint="https://oss-cn-beijing.aliyuncs.com",
            access_key_id="test_key_id",
            access_key_secret="test_key_secret",
            bucket_name="test-bucket",
            bid="test",
            max_file_size=config.max_file_size
        )

        self.assertEqual(service, mock_oss_instance)

    def test_create_storage_service_default_nas(self):
        """测试默认创建NAS存储服务"""
        config = Settings(storage_type="unknown")  # 未知类型应该默认为NAS
        service = create_storage_service(config)

        self.assertIsInstance(service, FileStorageService)


if __name__ == '__main__':
    unittest.main()
