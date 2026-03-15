"""
OSS存储服务单元测试
"""

import os
import pytest
import tempfile
import shutil
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock

# 添加项目根目录到Python路径
import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.services.oss_storage_service import OSSStorageService
from app.services.temp_path_service import init_temp_path_service
from app.utils.oss_client import OSSClient, OSSClientError


class TestOSSStorageService:
    """OSS存储服务单元测试类"""
    
    @pytest.fixture
    def mock_oss_client(self):
        """模拟OSS客户端"""
        mock_client = Mock(spec=OSSClient)
        mock_client.bucket_name = "test-bucket"
        mock_client.bid = "test"
        mock_client.test_connection.return_value = True
        mock_client.generate_object_key.return_value = "test/task-123/file.txt"
        mock_client.upload_file.return_value = "https://test-bucket.oss-cn-beijing.aliyuncs.com/test/task-123/file.txt"
        mock_client.object_exists.return_value = True
        mock_client.get_object_info.return_value = {
            'size': 100,
            'last_modified': '2023-01-01T00:00:00Z',
            'etag': 'abc123',
            'content_type': 'text/plain'
        }
        mock_client.delete_object.return_value = True
        return mock_client
    
    @pytest.fixture
    def oss_service(self, mock_oss_client):
        """创建OSS存储服务实例"""
        # 初始化统一临时路径服务
        temp_dir = tempfile.mkdtemp()
        init_temp_path_service(temp_dir)

        with patch('app.services.oss_storage_service.create_oss_client', return_value=mock_oss_client):
            service = OSSStorageService(
                endpoint="https://oss-cn-beijing.aliyuncs.com",
                access_key_id="test_key_id",
                access_key_secret="test_key_secret",
                bucket_name="test-bucket",
                bid="test"
            )
            return service
    
    @pytest.fixture
    def temp_result_dir(self):
        """创建临时结果目录"""
        temp_dir = Path(tempfile.mkdtemp())
        
        # 创建测试文件
        (temp_dir / "document.json").write_text('{"title": "test"}')
        (temp_dir / "metadata.json").write_text('{"pages": 1}')
        
        # 创建子目录
        images_dir = temp_dir / "images"
        images_dir.mkdir()
        (images_dir / "page_1.png").write_text("fake image data")
        
        yield temp_dir
        
        # 清理
        shutil.rmtree(temp_dir)
    
    def test_init_success(self, mock_oss_client):
        """测试OSS存储服务初始化成功"""
        with patch('app.services.oss_storage_service.create_oss_client', return_value=mock_oss_client):
            service = OSSStorageService(
                endpoint="https://oss-cn-beijing.aliyuncs.com",
                access_key_id="test_key_id",
                access_key_secret="test_key_secret",
                bucket_name="test-bucket",
                bid="test"
            )
            
            assert service.oss_client == mock_oss_client
            mock_oss_client.test_connection.assert_called_once()
    
    def test_init_connection_failure(self, mock_oss_client):
        """测试OSS连接失败"""
        mock_oss_client.test_connection.return_value = False
        
        with patch('app.services.oss_storage_service.create_oss_client', return_value=mock_oss_client):
            with pytest.raises(OSSClientError):
                OSSStorageService(
                    endpoint="https://oss-cn-beijing.aliyuncs.com",
                    access_key_id="test_key_id",
                    access_key_secret="test_key_secret",
                    bucket_name="test-bucket",
                    bid="test"
                )
    
    def test_validate_file_success(self, oss_service):
        """测试文件验证成功"""
        mock_file = Mock()
        mock_file.filename = "test.pdf"
        mock_file.size = 1024
        
        is_valid, message = oss_service.validate_file(mock_file)
        
        assert is_valid is True
        assert message == ""
    
    def test_validate_file_no_filename(self, oss_service):
        """测试文件名为空"""
        mock_file = Mock()
        mock_file.filename = None
        
        is_valid, message = oss_service.validate_file(mock_file)
        
        assert is_valid is False
        assert "文件名不能为空" in message
    
    def test_validate_file_size_exceeded(self, oss_service):
        """测试文件大小超限"""
        mock_file = Mock()
        mock_file.filename = "test.pdf"
        mock_file.size = 200 * 1024 * 1024  # 200MB
        
        is_valid, message = oss_service.validate_file(mock_file)
        
        assert is_valid is False
        assert "文件大小超过限制" in message
    
    def test_validate_file_unsupported_extension(self, oss_service):
        """测试不支持的文件类型"""
        mock_file = Mock()
        mock_file.filename = "test.exe"
        mock_file.size = 1024
        
        is_valid, message = oss_service.validate_file(mock_file)
        
        assert is_valid is False
        assert "不支持的文件类型" in message
    
    def test_save_result_zip_success(self, oss_service, temp_result_dir):
        """测试保存结果文件成功"""
        task_id = "test-task-123"
        filename = "test.pdf"
        
        # 模拟bucket.list_objects方法
        mock_bucket = Mock()
        oss_service.oss_client.bucket = mock_bucket
        
        result_path = oss_service.save_result_zip(task_id, temp_result_dir, filename)
        
        # 验证返回的OSS路径格式
        expected_path = f"{oss_service.oss_client.bucket_name}/{oss_service.oss_client.bid}/{task_id}/"
        assert result_path == expected_path
        
        # 验证上传文件被调用
        assert oss_service.oss_client.upload_file.call_count >= 3  # 至少上传3个文件
    
    def test_save_result_zip_empty_directory(self, oss_service):
        """测试空结果目录"""
        empty_dir = Path(tempfile.mkdtemp())
        task_id = "test-task-123"
        filename = "test.pdf"
        
        try:
            with pytest.raises(ValueError, match="结果目录为空"):
                oss_service.save_result_zip(task_id, empty_dir, filename)
        finally:
            shutil.rmtree(empty_dir)
    
    def test_get_result_file_info_success(self, oss_service):
        """测试获取文件信息成功"""
        oss_path = "test-bucket/test/task-123/"
        
        # 模拟list_objects返回
        mock_obj = Mock()
        mock_obj.key = "test/task-123/document.json"
        mock_obj.size = 100
        mock_obj.last_modified = "2023-01-01T00:00:00Z"
        
        mock_result = Mock()
        mock_result.object_list = [mock_obj]
        
        oss_service.oss_client.bucket.list_objects.return_value = mock_result
        
        file_info = oss_service.get_result_file_info(oss_path)
        
        assert file_info['exists'] is True
        assert file_info['file_count'] == 1
        assert file_info['total_size'] == 100
        assert len(file_info['files']) == 1
    
    def test_get_result_file_info_not_found(self, oss_service):
        """测试文件不存在"""
        oss_path = "test-bucket/test/task-123/"
        
        # 模拟空的list_objects返回
        mock_result = Mock()
        mock_result.object_list = []
        
        oss_service.oss_client.bucket.list_objects.return_value = mock_result
        
        file_info = oss_service.get_result_file_info(oss_path)
        
        assert file_info['exists'] is False
        assert "No files found" in file_info['error']
    
    def test_get_result_file_info_invalid_path(self, oss_service):
        """测试无效的OSS路径"""
        invalid_path = "invalid/path"
        
        file_info = oss_service.get_result_file_info(invalid_path)
        
        assert file_info['exists'] is False
        assert "Invalid OSS path format" in file_info['error']
    
    def test_cleanup_temp_files_success(self, oss_service):
        """测试清理临时文件成功"""
        task_id = "test-task-123"
        
        # 创建临时目录
        temp_base = Path(tempfile.gettempdir())
        temp_dirs = [
            temp_base / "oss_temp" / task_id,
            temp_base / "oss_zip" / task_id
        ]
        
        for temp_dir in temp_dirs:
            temp_dir.mkdir(parents=True, exist_ok=True)
            (temp_dir / "test.txt").write_text("test")
        
        result = oss_service.cleanup_temp_files(task_id)
        
        assert result is True
        
        # 验证目录被删除
        for temp_dir in temp_dirs:
            assert not temp_dir.exists()
    
    def test_cleanup_expired_results(self, oss_service):
        """测试清理过期结果"""
        # OSS模式下应该返回0（由OSS生命周期规则处理）
        result = oss_service.cleanup_expired_results(7)
        assert result == 0
    
    def test_get_storage_stats(self, oss_service):
        """测试获取存储统计信息"""
        stats = oss_service.get_storage_stats()
        
        assert stats['storage_type'] == 'oss'
        assert stats['bucket_name'] == 'test-bucket'
        assert stats['bid'] == 'test'
        assert 'endpoint' in stats
        assert 'note' in stats


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
