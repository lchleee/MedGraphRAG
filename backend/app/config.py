"""系统配置。

统一从项目根目录的 .env 文件读取敏感配置，源代码中不得硬编码任何密钥。
字段说明见项目根目录的 .env.example。
"""

import os

from dotenv import load_dotenv

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

load_dotenv(os.path.join(PROJECT_ROOT, ".env"))


class Config:
    # Neo4j 图数据库
    NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
    NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "")

    # 大语言模型服务（OpenAI 兼容接口，默认 DeepSeek）
    GLM_API_KEY = os.getenv("GLM_API_KEY", "")
    GLM_BASE_URL = os.getenv("GLM_BASE_URL", "https://api.deepseek.com/v1")
    GLM_MODEL = os.getenv("GLM_MODEL", "deepseek-chat")

    # 向量库与嵌入模型
    CHROMA_PATH = os.getenv("CHROMA_PATH", os.path.join(PROJECT_ROOT, "data", "chroma"))
    EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-zh-v1.5")

    # 服务
    HOST = os.getenv("HOST", "127.0.0.1")
    PORT = int(os.getenv("PORT", "5000"))

    # ===== 健康风险评估（新增模块，均为可选配置，不设置时使用默认值）=====
    # 评估记录持久化到 SQLite（课程原型，不引入额外数据库服务）
    ASSESSMENT_DB_PATH = os.getenv(
        "ASSESSMENT_DB_PATH",
        os.path.join(PROJECT_ROOT, "backend", "data", "health_assessment.db"),
    )
    # 模块总开关：关闭后评估接口统一返回 ASSESSMENT_DISABLED
    ASSESSMENT_ENABLED = os.getenv("ASSESSMENT_ENABLED", "true").lower() in ("1", "true", "yes", "on")
    # 症状自由文本的最大长度
    ASSESSMENT_MAX_TEXT_LENGTH = int(os.getenv("ASSESSMENT_MAX_TEXT_LENGTH", "600"))
    # 匿名会话 Cookie（系统无用户认证，详见 services/health/session.py）
    ASSESSMENT_SESSION_COOKIE = os.getenv("ASSESSMENT_SESSION_COOKIE", "ha_session")
    ASSESSMENT_SESSION_DAYS = int(os.getenv("ASSESSMENT_SESSION_DAYS", "30"))
