"""
统一API响应格式定义
基于KISS原则设计的简洁统一响应体
"""

from typing import Any, Optional


class UnifiedResponse:
    """统一API响应格式类"""
    
    @staticmethod
    def success(data: Any = None, message: str = None) -> dict:
        """
        成功响应 - 始终返回HTTP 200
        
        Args:
            data: 响应数据
            message: 响应消息，默认为"操作成功"
            
        Returns:
            dict: 统一格式的成功响应
        """
        return {
            "code": 200,
            "message": message or "操作成功",
            "data": data
        }
    
    @staticmethod
    def error(code: int, message: str = None, data: Any = None) -> dict:
        """
        错误响应 - HTTP状态码与code保持一致
        
        Args:
            code: 错误码（与HTTP状态码一致）
            message: 错误消息
            data: 错误相关数据（通常为None）
            
        Returns:
            dict: 统一格式的错误响应
        """
        # 导入常量以获取默认错误消息
        from app.constants import API_RESPONSE_MESSAGES
        
        return {
            "code": code,
            "message": message or API_RESPONSE_MESSAGES.get(code, "未知错误"),
            "data": data
        }
    
    @staticmethod
    def task_status(task_data: dict, message: str = None) -> dict:
        """
        任务状态响应 - 专门用于任务状态查询
        无论任务是什么业务状态，API调用都是成功的
        
        Args:
            task_data: 任务数据（包含status, status_name等业务状态）
            message: 响应消息，默认为"查询成功"
            
        Returns:
            dict: 统一格式的任务状态响应
        """
        return UnifiedResponse.success(
            data=task_data,
            message=message or "查询成功"
        )
