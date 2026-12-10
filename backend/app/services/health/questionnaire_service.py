"""问卷加载、条件显隐与答案校验。

问卷配置独立存放在 ``configs/questionnaires/<disease_id>.json``，由本模块：
- 读取并校验结构（题目 ID 唯一、选项合法、showIf 只引用已出现的问题）；
- 按 showIf 只返回当前应显示的问题；
- 校验答案类型/取值，隐藏题目的答案不计入评估。
"""

import json
from pathlib import Path

from app.services.health import conditions, config_loader

QUESTION_TYPES = ("single", "multi", "scale", "number")
_cache: dict[str, tuple[float, dict]] = {}


class QuestionnaireError(Exception):
    """问卷不存在或结构不合法，或答案不合法。"""


def _path(disease_id: str) -> Path:
    return config_loader.QUESTIONNAIRE_DIR / f"{disease_id}.json"


def load(disease_id: str) -> dict:
    """读取并校验问卷（按文件 mtime 缓存）。"""
    path = _path(disease_id)
    if not path.exists():
        raise QuestionnaireError(f"评估项目 {disease_id} 的问卷尚未配置")

    mtime = path.stat().st_mtime
    cached = _cache.get(disease_id)
    if cached and cached[0] == mtime:
        return cached[1]

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise QuestionnaireError(f"问卷配置不是合法 JSON：{exc}") from exc

    _validate(payload, disease_id)
    _cache[disease_id] = (mtime, payload)
    return payload


def reset_cache() -> None:
    _cache.clear()


def _validate(payload: dict, disease_id: str) -> None:
    if payload.get("diseaseId") != disease_id:
        raise QuestionnaireError(
            f"问卷配置的 diseaseId（{payload.get('diseaseId')}）与文件名（{disease_id}）不一致"
        )
    if not payload.get("version"):
        raise QuestionnaireError("问卷缺少 version")

    questions = payload.get("questions")
    if not isinstance(questions, list) or not questions:
        raise QuestionnaireError("问卷 questions 必须是非空数组")

    seen: set[str] = set()
    for question in questions:
        question_id = question.get("id")
        if not question_id or not isinstance(question_id, str):
            raise QuestionnaireError("题目缺少 id")
        if question_id in seen:
            raise QuestionnaireError(f"题目 id 重复：{question_id}")
        if question.get("type") not in QUESTION_TYPES:
            raise QuestionnaireError(f"题目 {question_id} 的 type 不合法")
        if not question.get("title"):
            raise QuestionnaireError(f"题目 {question_id} 缺少标题")

        if question["type"] in ("single", "multi"):
            options = question.get("options") or []
            if not options:
                raise QuestionnaireError(f"题目 {question_id} 缺少选项")
            values = [option.get("value") for option in options]
            if any(value is None for value in values):
                raise QuestionnaireError(f"题目 {question_id} 存在缺少 value 的选项")
            if len(set(values)) != len(values):
                raise QuestionnaireError(f"题目 {question_id} 的选项 value 重复")
        if question["type"] in ("scale", "number"):
            if not isinstance(question.get("min"), (int, float)):
                raise QuestionnaireError(f"题目 {question_id} 缺少 min")
            if not isinstance(question.get("max"), (int, float)):
                raise QuestionnaireError(f"题目 {question_id} 缺少 max")
            if question["min"] > question["max"]:
                raise QuestionnaireError(f"题目 {question_id} 的 min 大于 max")

        show_if = question.get("showIf")
        if show_if:
            refs = conditions.references(show_if)
            unknown = refs - seen
            if unknown:
                raise QuestionnaireError(
                    f"题目 {question_id} 的 showIf 引用了未定义或后置的问题：{'、'.join(sorted(unknown))}"
                )
        seen.add(question_id)


def _question_map(payload: dict) -> dict:
    return {question["id"]: question for question in payload["questions"]}


def visible_questions(disease_id: str, answers: dict | None = None) -> list[dict]:
    """按 showIf 计算当前应显示的问题集合（按原顺序）。"""
    payload = load(disease_id)
    answers = answers or {}

    visible: list[dict] = []
    for question in payload["questions"]:
        show_if = question.get("showIf")
        if not show_if or conditions.evaluate(show_if, answers):
            visible.append(question)
    return visible


def normalize_answers(raw) -> dict:
    """把 {"qid": value} 或 [{"questionId":..., "value":...}] 统一为字典。"""
    if raw is None:
        return {}
    if isinstance(raw, dict):
        return dict(raw)
    if isinstance(raw, list):
        normalized: dict = {}
        for item in raw:
            if not isinstance(item, dict):
                raise QuestionnaireError("answers 数组元素必须是对象")
            question_id = item.get("questionId") or item.get("question_id")
            if not question_id:
                raise QuestionnaireError("answers 数组元素缺少 questionId")
            normalized[question_id] = item.get("value")
        return normalized
    raise QuestionnaireError("answers 必须是对象或数组")


def validate_answers(disease_id: str, raw_answers) -> dict:
    """校验答案。

    Returns:
        {"answers": 仅含可见题目的答案, "errors": [...], "missing": [...], "ignored": [...]}

    ``errors`` 非空表示答案格式错误；``missing`` 为缺失的必答题目。
    """
    payload = load(disease_id)
    answers = normalize_answers(raw_answers)
    questions = payload["questions"]

    errors: list[dict] = []
    missing: list[str] = []
    ignored: list[str] = []
    cleaned: dict = {}

    unknown = [qid for qid in answers if qid not in {q["id"] for q in questions}]
    for question_id in unknown:
        errors.append({"questionId": question_id, "message": "题目不存在"})

    for question in questions:
        question_id = question["id"]
        show_if = question.get("showIf")
        if show_if and not conditions.evaluate(show_if, answers):
            if question_id in answers:
                ignored.append(question_id)
            continue

        if question_id not in answers or answers[question_id] in (None, "", []):
            if question.get("required"):
                missing.append(question_id)
            continue

        message = _validate_value(question, answers[question_id])
        if message:
            errors.append({"questionId": question_id, "message": message})
        else:
            cleaned[question_id] = answers[question_id]

    return {"answers": cleaned, "errors": errors, "missing": missing, "ignored": ignored}


def _validate_value(question: dict, value) -> str | None:
    question_type = question["type"]

    if question_type == "single":
        allowed = [option["value"] for option in question["options"]]
        if value not in allowed:
            return f"取值必须是 {'、'.join(str(v) for v in allowed)} 之一"
        return None

    if question_type == "multi":
        if not isinstance(value, list):
            return "多选答案必须是数组"
        allowed = [option["value"] for option in question["options"]]
        invalid = [item for item in value if item not in allowed]
        if invalid:
            return f"包含不存在的选项：{'、'.join(str(v) for v in invalid)}"
        return None

    # scale / number
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return "答案必须是数值"
    if value < question["min"] or value > question["max"]:
        return f"答案必须在 {question['min']}–{question['max']} 之间"
    return None


def public_view(disease_id: str, answers: dict | None = None) -> dict:
    """返回给前端的安全视图（含全部题目与版本信息）。

    注意：``questions`` 必须返回**全部题目**（带 ``showIf``），由前端根据用户作答
    实时显隐。若只返回「当前可见」的题目，条件题（如偏头痛的持续时间、
    失眠的他人察觉、反流的自行服药）在答题过程中永远无法出现，而规则引擎在提交时
    又会要求这些必答题，导致提交必然失败。
    """
    payload = load(disease_id)
    visible = visible_questions(disease_id, answers)
    project = config_loader.get_project(disease_id) or {}
    conditional = sum(1 for question in payload["questions"] if question.get("showIf"))

    return {
        "diseaseId": disease_id,
        "title": payload.get("title"),
        "intro": payload.get("intro"),
        "version": payload.get("version"),
        "status": payload.get("status", "demo"),
        "estimatedMinutes": payload.get("estimatedMinutes") or project.get("estimatedMinutes"),
        "instrument": payload.get("instrument", {}),
        "instrumentStatusLabel": project.get("statusLabel"),
        "questions": payload["questions"],
        "totalQuestions": len(payload["questions"]),
        "visibleQuestions": len(visible),
        "conditionalQuestions": conditional,
        "ruleVersion": project.get("ruleVersion"),
        "disclaimer": config_loader.load_diseases().get("disclaimer"),
    }


def describe_questions(disease_id: str, question_ids: list[str]) -> list[dict]:
    """把题目 ID 转成「第 n 题 + 题干」，用于面向用户的提示。"""
    payload = load(disease_id)
    index_map = {question["id"]: (index + 1, question.get("title", ""))
                 for index, question in enumerate(payload["questions"])}
    described: list[dict] = []
    for question_id in question_ids:
        number, title = index_map.get(question_id, (None, "未知题目"))
        described.append(
            {
                "id": question_id,
                "number": number,
                "title": title if len(title) <= 30 else title[:30] + "…",
            }
        )
    return described


def format_missing(disease_id: str, question_ids: list[str]) -> str:
    """生成易懂的「还有几道必答题未完成」提示。"""
    described = describe_questions(disease_id, question_ids)
    if not described:
        return "答案不完整，请检查是否有必答题未填写"

    parts = [
        f"第 {item['number']} 题「{item['title']}」" if item["number"] else f"「{item['title']}」"
        for item in described[:5]
    ]
    suffix = "" if len(described) <= 5 else f" 等 {len(described)} 道题"
    return f"还有 {len(described)} 道必答题未完成：{'、'.join(parts)}{suffix}"
