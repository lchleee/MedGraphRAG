"""大语言模型统一调用封装。

通过 OpenAI 兼容接口访问 .env 中配置的服务商（默认 DeepSeek）。
更换服务商时只需修改 .env 中的 GLM_BASE_URL、GLM_API_KEY 与 GLM_MODEL，
无需改动调用方代码。
"""

from openai import OpenAI

from app.config import Config


class LLMError(Exception):
    """模型调用失败（未配置密钥、网络异常、服务端错误等）。"""


def chat(
    prompt: str,
    system_prompt: str | None = None,
    temperature: float = 0.2,
    max_tokens: int = 1024,
) -> str:
    """调用大语言模型并返回回答文本。

    Args:
        prompt: 用户输入内容。
        system_prompt: 可选的系统提示词。
        temperature: 生成温度，实验对比时应保持一致。
        max_tokens: 回答最大 token 数。

    Raises:
        LLMError: 未配置密钥或调用失败时抛出，调用方不得将失败伪装成正常回答。
    """
    if not Config.GLM_API_KEY:
        raise LLMError("未配置 GLM_API_KEY，请复制 .env.example 为 .env 并填写 API Key")

    client = OpenAI(api_key=Config.GLM_API_KEY, base_url=Config.GLM_BASE_URL)

    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    try:
        response = client.chat.completions.create(
            model=Config.GLM_MODEL,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
    except Exception as exc:  # noqa: BLE001 统一转为业务错误
        raise LLMError(f"模型调用失败：{exc}") from exc

    content = response.choices[0].message.content
    if not content:
        raise LLMError("模型返回内容为空")
    return content
