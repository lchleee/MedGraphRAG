"""自然语言症状 → 结构化症状。

约束：
- 只做**信息抽取**，不做诊断、不推断文本中没有的症状；
- 模型输出必须是严格 JSON，经校验后才返回；非法输出会重试一次，
  仍失败则降级为「别名词典关键词匹配」并明确标注 ``llmStatus``；
- 抽取结果 ``confirmed=False``，必须由用户确认或修改后才能用于评估
  （不能把 AI 提取结果当成用户真实症状）。
"""

import json
import re

from app.config import Config
from app.services import entity_matcher
from app.services.llm_client import LLMError
from app.services import llm_client

SYSTEM_PROMPT = (
    "你是医学信息结构化助手，只负责从用户自述中抽取症状信息。"
    "不得作出诊断，不得推断用户没有提到的症状，不得补充医学建议。"
    "必须只输出 JSON，不要输出解释性文字。"
)

MAX_SYMPTOMS = 12
MAX_NAME_LENGTH = 20
FIELDS = ("duration", "frequency", "severity")

_JSON_BLOCK = re.compile(r"\{.*\}", re.S)


class SymptomExtractionError(Exception):
    """症状抽取失败（文本为空或超长等）。"""


def extract(text: str) -> dict:
    """从自然语言中抽取结构化症状。

    永远不会因为模型故障而抛出：模型不可用时返回 ``llmStatus="unavailable"``
    的关键词匹配结果，由前端提示用户手动补充。
    """
    text = (text or "").strip()
    if not text:
        raise SymptomExtractionError("症状描述不能为空")
    if len(text) > Config.ASSESSMENT_MAX_TEXT_LENGTH:
        raise SymptomExtractionError(
            f"症状描述不能超过 {Config.ASSESSMENT_MAX_TEXT_LENGTH} 个字符"
        )

    try:
        raw = llm_client.chat(_build_prompt(text), system_prompt=SYSTEM_PROMPT,
                              temperature=0.0, max_tokens=800)
    except LLMError as exc:
        degraded = _keyword_fallback(text)
        degraded["llmStatus"] = "unavailable"
        degraded["notes"].append(f"模型服务不可用，已改用关键词匹配，请手动核对并补充：{exc}")
        return degraded

    payload = _parse(raw)
    if payload is None:
        # 重试一次，明确要求只输出 JSON
        try:
            raw = llm_client.chat(
                _build_prompt(text, strict=True),
                system_prompt=SYSTEM_PROMPT,
                temperature=0.0,
                max_tokens=800,
            )
        except LLMError as exc:
            degraded = _keyword_fallback(text)
            degraded["llmStatus"] = "unavailable"
            degraded["notes"].append(f"模型调用失败，已改用关键词匹配：{exc}")
            return degraded
        payload = _parse(raw)

    if payload is None:
        degraded = _keyword_fallback(text)
        degraded["llmStatus"] = "degraded"
        degraded["notes"].append("模型未返回合法 JSON，已改用关键词匹配，请手动核对。")
        return degraded

    result = _to_result(payload)
    result["llmStatus"] = "ok"
    if result["unmatched"]:
        result["notes"].append(
            "以下症状未能在知识图谱中找到对应实体，将按原始文本保留：" + "、".join(result["unmatched"])
        )
    return result


def _build_prompt(text: str, strict: bool = False) -> str:
    prompt = (
        "请从下面的用户自述中抽取症状信息，只输出 JSON，不要输出任何其他文字。\n\n"
        f"用户自述：{text}\n\n"
        "输出格式：\n"
        '{"symptoms": [{"name": "症状名称", "duration": "持续时间或 null",'
        ' "frequency": "发生频率或 null", "severity": "严重程度或 null"}],'
        ' "duration": "整体持续时间或 null", "frequency": "整体频率或 null",'
        ' "severity": "整体严重程度或 null"}\n\n'
        "要求：\n"
        "1. 只抽取文本中明确提到的症状，不要推断、不要补充；\n"
        "2. 症状名称使用常见中文医学名词，尽量简短（如「头痛」「反酸」）；\n"
        "3. 未提到的字段填 null，不要编造数值；\n"
        f"4. 最多 {MAX_SYMPTOMS} 个症状。"
    )
    if strict:
        prompt += "\n5. 上一次输出不是合法 JSON。这次必须只输出一个 JSON 对象，不要使用代码块标记。"
    return prompt


def _parse(raw: str) -> dict | None:
    """解析并校验模型输出，失败返回 None。"""
    if not raw:
        return None
    text = raw.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = re.sub(r"^json\s*", "", text.strip(), flags=re.I)
    match = _JSON_BLOCK.search(text)
    if match:
        text = match.group(0)
    try:
        payload = json.loads(text)
    except (json.JSONDecodeError, ValueError):
        return None
    if not isinstance(payload, dict):
        return None
    symptoms = payload.get("symptoms")
    if not isinstance(symptoms, list) or len(symptoms) > MAX_SYMPTOMS:
        return None
    for item in symptoms:
        if not isinstance(item, dict):
            return None
        name = item.get("name")
        if not isinstance(name, str) or not name.strip():
            return None
        if len(name.strip()) > MAX_NAME_LENGTH:
            return None
    for field in FIELDS:
        if field in payload and payload[field] is not None and not isinstance(payload[field], str):
            return None
    return payload


def _to_result(payload: dict) -> dict:
    symptoms: list[dict] = []
    unmatched: list[str] = []
    seen: set[str] = set()

    for item in payload.get("symptoms") or []:
        name = item["name"].strip()
        if name in seen:
            continue
        seen.add(name)

        entity_id = _match_symptom_entity(name)
        if entity_id is None:
            unmatched.append(name)

        symptoms.append(
            {
                "symptomName": name,
                "graphEntityId": entity_id,
                "duration": item.get("duration"),
                "frequency": item.get("frequency"),
                "severity": item.get("severity"),
                "extractionSource": "llm",
                "confirmed": False,
                "rawText": None,
            }
        )

    return {
        "symptoms": symptoms,
        "unmatched": unmatched,
        "duration": payload.get("duration"),
        "frequency": payload.get("frequency"),
        "severity": payload.get("severity"),
        "source": "llm",
        "notes": [],
    }


def _match_symptom_entity(name: str) -> str | None:
    """把症状名映射到图谱中的症状实体（只接受 Symptom 类型）。"""
    for match in entity_matcher.match_entities(name):
        if match["entity_type"] == "Symptom":
            return match["entity_id"]
    return None


def _keyword_fallback(text: str) -> dict:
    """模型不可用时的降级方案：只用别名词典匹配已知症状。"""
    symptoms: list[dict] = []
    seen: set[str] = set()
    for match in entity_matcher.match_entities(text):
        if match["entity_type"] != "Symptom":
            continue
        if match["alias"] in seen:
            continue
        seen.add(match["alias"])
        symptoms.append(
            {
                "symptomName": match["alias"],
                "graphEntityId": match["entity_id"],
                "duration": None,
                "frequency": None,
                "severity": None,
                "extractionSource": "keyword",
                "confirmed": False,
                "rawText": None,
            }
        )
        if len(symptoms) >= MAX_SYMPTOMS:
            break

    notes = ["本次使用关键词匹配（未调用或未能使用大模型），结果可能不完整，请手动补充。"]
    if not symptoms:
        notes.append("未能从描述中识别出知识图谱内的已知症状，请手动填写。")

    return {
        "symptoms": symptoms,
        "unmatched": [],
        "duration": None,
        "frequency": None,
        "severity": None,
        "source": "keyword",
        "notes": notes,
    }
