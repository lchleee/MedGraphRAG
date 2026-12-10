"""健康评估规则引擎。

职责与边界（需求说明书第十二、十三章对应实现）：

1. **只依赖配置**：规则、阈值、分级全部来自 ``configs/``，代码中不写死任何
   临床阈值，也不调用大语言模型；
2. **独立得出结果**：风险等级由本模块计算，LLM 只能解释，不能修改；
3. **固定执行顺序**：输入完整性 → 适用人群/排除条件 → 危险信号 → 评分规则 → 分级；
4. **危险信号优先**：命中即中断普通分级，风险等级直接提升为 ``urgent``（急诊）
   或至少 ``high``（尽快就医），并单独返回 ``redFlags`` 供前端置顶展示。

输出结构（``evaluate`` 的返回值）是前端、报告服务与数据库的共同契约。
"""

import json
from datetime import datetime
from pathlib import Path

from app.services.health import conditions, config_loader, questionnaire_service

# 风险等级由低到高，用于「红旗提升等级」时的比较
RISK_ORDER = ("low", "moderate", "high", "very_high", "urgent")
EMERGENCY_LEVEL = "urgent"

_cache: dict[str, tuple[float, dict]] = {}
_safety_cache: tuple[float, dict] | None = None


class RuleEngineError(Exception):
    """规则配置缺失/不合法，或无法给出可靠结果。"""


def reset_cache() -> None:
    global _safety_cache
    _cache.clear()
    _safety_cache = None


# ---------------------------------------------------------------------------
# 配置加载
# ---------------------------------------------------------------------------

def _rules_path(disease_id: str) -> Path:
    return config_loader.RULES_DIR / f"{disease_id}.json"


def load_rules(disease_id: str) -> dict:
    path = _rules_path(disease_id)
    if not path.exists():
        raise RuleEngineError(f"评估项目 {disease_id} 的规则尚未配置")

    mtime = path.stat().st_mtime
    cached = _cache.get(disease_id)
    if cached and cached[0] == mtime:
        return cached[1]

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuleEngineError(f"规则配置不是合法 JSON：{exc}") from exc

    _validate_rules(payload, disease_id)
    _cache[disease_id] = (mtime, payload)
    return payload


def load_safety_flags() -> dict:
    global _safety_cache
    path = config_loader.SAFETY_FLAGS_FILE
    if not path.exists():
        raise RuleEngineError("安全规则（safety_flags.json）缺失")

    mtime = path.stat().st_mtime
    if _safety_cache and _safety_cache[0] == mtime:
        return _safety_cache[1]

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuleEngineError(f"安全规则不是合法 JSON：{exc}") from exc

    for rule in payload.get("globalRules", []):
        for field in ("code", "description", "questionId", "matchValue", "urgency", "advice"):
            if field not in rule:
                raise RuleEngineError(f"安全规则 {rule.get('code', '?')} 缺少字段 {field}")
        if rule["urgency"] not in ("emergency", "urgent"):
            raise RuleEngineError(f"安全规则 {rule['code']} 的 urgency 不合法")

    _safety_cache = (mtime, payload)
    return payload


def _validate_rules(payload: dict, disease_id: str) -> None:
    if payload.get("diseaseId") != disease_id:
        raise RuleEngineError("规则配置的 diseaseId 与文件名不一致")
    if not payload.get("version"):
        raise RuleEngineError("规则配置缺少 version")

    question_ids = {q["id"] for q in questionnaire_service.load(disease_id)["questions"]}

    for group in ("exclusions", "redFlags", "scoring"):
        for rule in payload.get(group) or []:
            for field in ("code", "description", "expression"):
                if field not in rule:
                    raise RuleEngineError(f"{group} 规则 {rule.get('code', '?')} 缺少字段 {field}")
            unknown = conditions.references(rule["expression"]) - question_ids
            if unknown:
                raise RuleEngineError(
                    f"{group} 规则 {rule['code']} 引用了问卷中不存在的问题：{'、'.join(sorted(unknown))}"
                )
            if group == "scoring" and "points" not in rule:
                raise RuleEngineError(f"评分规则 {rule['code']} 缺少 points")

    levels = payload.get("levels") or []
    if not levels:
        raise RuleEngineError("规则配置缺少 levels 分级")
    for level in levels:
        for field in ("level", "label", "min", "max", "summary", "advice"):
            if field not in level:
                raise RuleEngineError(f"分级配置缺少字段 {field}")
        if level["min"] > level["max"]:
            raise RuleEngineError(f"分级 {level['level']} 的 min 大于 max")


# ---------------------------------------------------------------------------
# 评估
# ---------------------------------------------------------------------------

def evaluate(disease_id: str, raw_answers, context: dict | None = None) -> dict:
    """执行规则评估。

    Returns:
        结构化结果，``status`` 取值：
        - ``incomplete``：必答题目缺失，不做任何评分；
        - ``not_applicable``：命中排除条件（人群不符/需专科评估）；
        - ``evaluated``：完成评估（可能命中危险信号）。
    """
    rules = load_rules(disease_id)
    safety = load_safety_flags()
    questionnaire = questionnaire_service.load(disease_id)

    validation = questionnaire_service.validate_answers(disease_id, raw_answers)
    answers = validation["answers"]

    now = datetime.now().isoformat(timespec="seconds")
    base = {
        "diseaseId": disease_id,
        "questionnaireVersion": questionnaire.get("version"),
        "ruleVersion": rules.get("version"),
        "configStatus": rules.get("status", "demo"),
        "statusLabel": rules.get("statusLabel"),
        "notice": rules.get("notice"),
        "disclaimer": safety.get("disclaimer"),
        "sources": rules.get("sources", []),
        "evaluatedAt": now,
        "answersUsed": answers,
    }

    # 1. 输入完整性
    if validation["errors"]:
        raise RuleEngineError(
            "答案格式不合法：" + "；".join(
                f"{e['questionId']} {e['message']}" for e in validation["errors"]
            )
        )
    if validation["missing"]:
        return {
            **base,
            "status": "incomplete",
            "riskLevel": None,
            "levelLabel": None,
            "summary": None,
            "advice": None,
            "score": None,
            "maxScore": _max_score(rules, questionnaire),
            "hits": [],
            "redFlags": [],
            "exclusions": [],
            "missingQuestions": validation["missing"],
            "ignoredAnswers": validation["ignored"],
        }

    # 2. 适用人群与排除条件
    exclusion_hits = [
        {
            "code": rule["code"],
            "description": rule["description"],
            "advice": rule.get("advice"),
            "source": rule.get("source", "规则配置"),
        }
        for rule in rules.get("exclusions") or []
        if conditions.evaluate(rule["expression"], answers, context)
    ]
    if exclusion_hits:
        return {
            **base,
            "status": "not_applicable",
            "riskLevel": None,
            "levelLabel": None,
            "summary": "；".join(hit["description"] for hit in exclusion_hits),
            "advice": " ".join(hit["advice"] for hit in exclusion_hits if hit["advice"]),
            "score": None,
            "maxScore": _max_score(rules, questionnaire),
            "hits": [],
            "redFlags": [],
            "exclusions": exclusion_hits,
            "missingQuestions": [],
            "ignoredAnswers": validation["ignored"],
        }

    # 3. 危险信号（全局安全规则 + 疾病自定义红旗）
    red_flags = _evaluate_red_flags(disease_id, answers, rules, safety)
    emergency = any(flag["urgency"] == "emergency" for flag in red_flags)
    urgent = any(flag["urgency"] == "urgent" for flag in red_flags)

    # 4. 评分规则
    hits: list[dict] = []
    score = 0
    for rule in rules.get("scoring") or []:
        if not conditions.evaluate(rule["expression"], answers, context):
            continue
        points = _rule_points(rule, answers, questionnaire)
        if points <= 0:
            continue
        score += points
        hits.append(
            {
                "ruleCode": rule["code"],
                "ruleName": rule["description"],
                "points": points,
                "source": rule.get("source", "规则配置"),
            }
        )

    max_score = _max_score(rules, questionnaire)

    # 5. 分级：危险信号优先于普通评分
    if emergency:
        risk_level = EMERGENCY_LEVEL
        level_label = "需立即就医"
        summary = "填写的信息中包含需要立即就医的警示信号。"
        advice = safety.get("emergencyAdvice")
    elif urgent:
        level = _band(rules, score)
        risk_level = level["level"]
        if RISK_ORDER.index(risk_level) < RISK_ORDER.index("high"):
            risk_level = "high"
        level_label = "需尽快就医"
        summary = "填写的信息中包含需要尽快就医评估的警示信号。"
        advice = safety.get("urgentAdvice") or level["advice"]
    else:
        level = _band(rules, score)
        risk_level = level["level"]
        level_label = level["label"]
        summary = level["summary"]
        advice = level["advice"]

    return {
        **base,
        "status": "evaluated",
        "riskLevel": risk_level,
        "levelLabel": level_label,
        "summary": summary,
        "advice": advice,
        "score": score,
        "maxScore": max_score,
        "hits": hits,
        "redFlags": red_flags,
        "exclusions": [],
        "missingQuestions": [],
        "ignoredAnswers": validation["ignored"],
    }


def _evaluate_red_flags(disease_id: str, answers: dict, rules: dict, safety: dict) -> list[dict]:
    flags: list[dict] = []

    for rule in safety.get("globalRules") or []:
        if answers.get(rule["questionId"]) == rule["matchValue"]:
            flags.append(
                {
                    "code": rule["code"],
                    "description": rule["description"],
                    "advice": rule["advice"],
                    "urgency": rule["urgency"],
                    "source": f"safety_flags.json@{safety.get('version')}",
                    "questionId": rule["questionId"],
                }
            )

    for rule in rules.get("redFlags") or []:
        if conditions.evaluate(rule["expression"], answers):
            flags.append(
                {
                    "code": rule["code"],
                    "description": rule["description"],
                    "advice": rule.get("advice"),
                    "urgency": rule.get("urgency", "urgent"),
                    "source": f"{disease_id}.rules@{rules.get('version')}",
                }
            )

    # 去重（同一 code 只保留一次）
    unique: dict[str, dict] = {}
    for flag in flags:
        unique.setdefault(flag["code"], flag)
    return list(unique.values())


def _rule_points(rule: dict, answers: dict, questionnaire: dict) -> int:
    points = rule["points"]
    if points == "answer":
        question_id = rule["expression"].get("question")
        value = answers.get(question_id)
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            return 0
        return int(value)
    return int(points)


def _max_score(rules: dict, questionnaire: dict) -> int:
    # 互斥规则（例如「每月 1–2 次」与「每月 3 次以上」）无法通过求和得知上限，
    # 因此优先采用规则文件中显式声明的 maxScore。
    if isinstance(rules.get("maxScore"), int):
        return rules["maxScore"]

    questions = {q["id"]: q for q in questionnaire["questions"]}
    total = 0
    for rule in rules.get("scoring") or []:
        points = rule["points"]
        if points == "answer":
            question = questions.get(rule["expression"].get("question"))
            total += int(question["max"]) if question else 0
        else:
            total += int(points)
    return total


def _band(rules: dict, score: int) -> dict:
    for level in rules["levels"]:
        if level["min"] <= score <= level["max"]:
            return level
    raise RuleEngineError(f"评分 {score} 未落在任何分级区间内，请检查规则配置")


def describe_levels(disease_id: str) -> list[dict]:
    """返回分级说明（供前端图例使用）。"""
    return [
        {"level": level["level"], "label": level["label"], "min": level["min"], "max": level["max"]}
        for level in load_rules(disease_id)["levels"]
    ]
