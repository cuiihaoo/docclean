"""
健康检查API路由
"""

from fastapi import APIRouter, HTTPException
from app.health.health_checker import health_checker, HealthStatus
from app.schemas.unified_response import UnifiedResponse

router = APIRouter(prefix="/health", tags=["健康检查"])

@router.get("/")
async def health_check():
    """基础健康检查"""
    try:
        results = await health_checker.run_all_checks()
        overall_status = health_checker.get_overall_status()
        
        # 根据整体状态设置HTTP状态码
        status_code = 200
        if overall_status == HealthStatus.DEGRADED:
            status_code = 200  # 降级但仍可用
        elif overall_status == HealthStatus.UNHEALTHY:
            status_code = 503  # 服务不可用
        
        summary = health_checker.get_health_summary()

        return UnifiedResponse.success(
            data=summary,
            message="健康检查完成"
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"健康检查失败: {str(e)}"
        )

@router.get("/detailed")
async def detailed_health_check():
    """详细健康检查"""
    try:
        results = await health_checker.run_all_checks()
        summary = health_checker.get_health_summary()
        
        return {
            "status": "success",
            "message": "详细健康检查完成",
            "data": {
                "overall_status": health_checker.get_overall_status().value,
                "checks": summary["checks"],
                "summary": summary["summary"],
                "timestamp": summary["timestamp"]
            }
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"详细健康检查失败: {str(e)}"
        )

@router.get("/check/{check_name}")
async def single_health_check(check_name: str):
    """单个组件健康检查"""
    try:
        if check_name not in health_checker.checks:
            raise HTTPException(
                status_code=404,
                detail=f"健康检查 '{check_name}' 不存在"
            )
        
        result = await health_checker.run_check(check_name)

        return UnifiedResponse.success(
            data=result.to_dict(),
            message=f"健康检查 '{check_name}' 完成"
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"健康检查 '{check_name}' 失败: {str(e)}"
        )

@router.get("/ready")
async def readiness_check():
    """就绪检查 - 用于Kubernetes等容器编排"""
    try:
        results = await health_checker.run_all_checks()
        overall_status = health_checker.get_overall_status()
        
        if overall_status == HealthStatus.UNHEALTHY:
            raise HTTPException(
                status_code=503,
                detail="服务未就绪"
            )
        
        return UnifiedResponse.success(
            data={"status": "ready"},
            message="服务已就绪"
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=503,
            detail=f"就绪检查失败: {str(e)}"
        )

@router.get("/live")
async def liveness_check():
    """存活检查 - 用于Kubernetes等容器编排"""
    try:
        # 存活检查通常只检查应用程序本身是否响应
        # 不检查外部依赖
        return UnifiedResponse.success(
            data={"status": "alive"},
            message="服务存活"
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"存活检查失败: {str(e)}"
        )
