"""MedGraphRAG 后端服务入口。

用法：
    python run.py
"""

from app import create_app
from app.config import Config

app = create_app()

if __name__ == "__main__":
    app.run(host=Config.HOST, port=Config.PORT, debug=True)
