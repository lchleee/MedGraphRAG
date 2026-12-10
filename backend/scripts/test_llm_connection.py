"""LLM 连通性测试脚本。

验证 .env 中的模型服务配置是否可用，用于完成 API Key 配置后的自检。

用法（在 backend 目录下）：
    python scripts/test_llm_connection.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.config import Config  # noqa: E402
from app.services import llm_client  # noqa: E402


def main() -> int:
    print(f"服务地址：{Config.GLM_BASE_URL}")
    print(f"模型名称：{Config.GLM_MODEL}")

    if not Config.GLM_API_KEY:
        print("[失败] 未配置 GLM_API_KEY。")
        print("       请复制项目根目录下的 .env.example 为 .env，并填入你的 API Key。")
        return 1

    print("正在调用模型……")
    try:
        reply = llm_client.chat("请用一句话回答：什么是检索增强生成（RAG）？")
    except llm_client.LLMError as exc:
        print(f"[失败] {exc}")
        return 1

    print("[成功] 模型连通正常，返回内容：")
    print(reply)
    return 0


if __name__ == "__main__":
    sys.exit(main())
