"""系统状态接口。"""

from flask import Blueprint

from app.config import Config
from app.utils.responses import success

bp = Blueprint("system", __name__, url_prefix="/api")


@bp.get("/health")
def health():
    """健康检查：返回服务状态与模型配置概况（不返回密钥）。"""
    return success(
        {
            "service": "MedGraphRAG backend",
            "status": "running",
            "llmConfigured": bool(Config.GLM_API_KEY),
            "llmBaseConfigured": bool(Config.GLM_BASE_URL),
            "llmModel": Config.GLM_MODEL,
        },
        message="服务运行正常",
    )
