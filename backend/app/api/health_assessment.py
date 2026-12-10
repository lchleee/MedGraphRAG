"""健康风险评估接口（新增模块）。

路径前缀 ``/api/health-assessment``，响应沿用 ``app.utils.responses`` 的统一结构
``{success, code, message, data, traceId}``。错误码在既有风格（大写常量）基础上新增：

- ``DISEASE_NOT_FOUND``：评估项目不存在
- ``CONFIG_ERROR``：评估配置缺失或格式错误
- ``REPOSITORY_ERROR``：评估记录读写失败
- ``ASSESSMENT_DISABLED``：模块被配置关闭

本模块只做健康风险筛查，不提供诊断。
"""

import re

from flask import Blueprint, request

from app.config import Config
from app.services.health import (
    config_loader,
    health_knowledge_service,
    health_report_service,
    health_rule_engine,
    questionnaire_service,
    repository,
    symptom_extraction_service,
)
from app.services.health import session as session_service
from app.utils.responses import fail, success

bp = Blueprint("health_assessment", __name__, url_prefix="/api/health-assessment")

ENTITY_ID_RE = re.compile(r"^(SYM|DIS|DRG|EXM)-\d{3}$")
EXTRACTION_SOURCES = ("llm", "keyword", "manual")

SESSION_LIMITATIONS = [
    "系统没有用户账号体系，评估记录按浏览器匿名会话保存，不是真实身份绑定。",
    "清除浏览器 Cookie、更换浏览器或更换设备后，历史记录将无法找回。",
    "同一台机器上使用同一浏览器的人都能看到该会话的历史记录，请勿在公用电脑上填写。",
]


def _disabled():
    return fail("健康风险评估模块已被配置关闭", code="ASSESSMENT_DISABLED")


@bp.get("/diseases")
def list_diseases():
    """获取评估项目列表（API-HA-01）。"""
    if not Config.ASSESSMENT_ENABLED:
        return _disabled()
    try:
        projects = config_loader.list_projects()
    except config_loader.ConfigError as exc:
        return fail(str(exc), code="CONFIG_ERROR")

    payload = config_loader.load_diseases()
    return success(
        {
            "diseases": projects,
            "total": len(projects),
            "schemaVersion": payload.get("schemaVersion"),
            "updatedAt": payload.get("updatedAt"),
            "disclaimer": payload.get("disclaimer"),
        }
    )


@bp.get("/diseases/<disease_id>")
def disease_detail(disease_id: str):
    """获取评估项目详情（API-HA-02）。"""
    if not Config.ASSESSMENT_ENABLED:
        return _disabled()
    try:
        project = config_loader.get_project(disease_id)
    except config_loader.ConfigError as exc:
        return fail(str(exc), code="CONFIG_ERROR")
    if project is None:
        return fail(f"评估项目不存在：{disease_id}", code="DISEASE_NOT_FOUND")

    return success(
        {
            "disease": project,
            "disclaimer": config_loader.load_diseases().get("disclaimer"),
        }
    )


@bp.get("/questionnaires/<disease_id>")
def questionnaire(disease_id: str):
    """获取评估问卷（API-HA-04）。

    返回题目、选项、显隐条件、问卷版本与规则版本；题目中不含任何计分阈值，
    阈值只存在于规则配置中，避免前端或模型自行推断风险等级。
    """
    if not Config.ASSESSMENT_ENABLED:
        return _disabled()
    try:
        project = config_loader.get_project(disease_id)
    except config_loader.ConfigError as exc:
        return fail(str(exc), code="CONFIG_ERROR")
    if project is None:
        return fail(f"评估项目不存在：{disease_id}", code="DISEASE_NOT_FOUND")

    try:
        payload = questionnaire_service.public_view(disease_id)
    except questionnaire_service.QuestionnaireError as exc:
        return fail(str(exc), code="QUESTIONNAIRE_NOT_FOUND")

    payload["levels"] = health_rule_engine.describe_levels(disease_id)
    return success(payload)


@bp.post("/start")
def start():
    """创建一次评估记录（API-HA-05）。

    请求体：{"diseaseId": str, "age": int|null, "sex": str|null, "duration": str|null}
    """
    if not Config.ASSESSMENT_ENABLED:
        return _disabled()

    payload = request.get_json(silent=True) or {}
    disease_id = (payload.get("diseaseId") or "").strip()
    if not disease_id:
        return fail("diseaseId 不能为空", code="INVALID_PARAMS")

    try:
        project = config_loader.get_project(disease_id)
    except config_loader.ConfigError as exc:
        return fail(str(exc), code="CONFIG_ERROR")
    if project is None:
        return fail(f"评估项目不存在：{disease_id}", code="DISEASE_NOT_FOUND")

    age = payload.get("age")
    if age is not None:
        if isinstance(age, bool) or not isinstance(age, int) or not 0 < age <= 120:
            return fail("age 必须是 1–120 之间的整数", code="INVALID_PARAMS")
    sex = (payload.get("sex") or "").strip() or None
    if sex is not None and len(sex) > 20:
        return fail("sex 长度不能超过 20 个字符", code="INVALID_PARAMS")
    duration = (payload.get("duration") or "").strip() or None
    if duration is not None and len(duration) > 100:
        return fail("duration 长度不能超过 100 个字符", code="INVALID_PARAMS")

    if not project["questionnaireReady"]:
        return fail("该评估项目的问卷尚未配置完成", code="QUESTIONNAIRE_NOT_FOUND")

    session_id, is_new = session_service.ensure_session_id()
    try:
        record = repository.create_record(
            session_id=session_id,
            assessment_type=disease_id,
            questionnaire_version=project["questionnaireVersion"],
            rule_version=project["ruleVersion"],
            graph_disease_id=project["graph"]["diseaseId"],
            age=age,
            sex=sex,
            duration=duration,
        )
    except repository.RepositoryError as exc:
        return fail(str(exc), code="REPOSITORY_ERROR")

    response = success(
        {
            "recordId": record["id"],
            "sessionId": session_id,
            "sessionIsNew": is_new,
            "diseaseId": disease_id,
            "status": record["status"],
            "questionnaireVersion": record["questionnaireVersion"],
            "ruleVersion": record["ruleVersion"],
            "createdAt": record["createdAt"],
        },
        message="评估记录已创建",
    )
    if is_new:
        session_service.attach_cookie(response, session_id)
    return response


def _normalize_symptoms(raw) -> tuple[list[dict] | None, str | None]:
    """校验并清洗结构化症状（用户确认后的结果）。"""
    if raw is None:
        return [], None
    if not isinstance(raw, list):
        return None, "symptoms 必须是数组"
    if len(raw) > 30:
        return None, "symptoms 最多 30 条"

    cleaned: list[dict] = []
    for item in raw:
        if not isinstance(item, dict):
            return None, "symptoms 元素必须是对象"
        name = (item.get("symptomName") or item.get("symptom_name") or "").strip()
        if not name:
            return None, "symptoms 元素缺少 symptomName"
        if len(name) > 50:
            return None, "症状名称不能超过 50 个字符"
        entity_id = (item.get("graphEntityId") or item.get("graph_entity_id") or "").strip() or None
        if entity_id and not ENTITY_ID_RE.match(entity_id):
            return None, f"graphEntityId 格式不合法：{entity_id}"
        source = (item.get("extractionSource") or item.get("extraction_source") or "manual").strip()
        if source not in EXTRACTION_SOURCES:
            return None, f"extractionSource 必须是 {'、'.join(EXTRACTION_SOURCES)} 之一"
        cleaned.append(
            {
                "symptomName": name,
                "graphEntityId": entity_id,
                "duration": (item.get("duration") or None),
                "frequency": (item.get("frequency") or None),
                "severity": (item.get("severity") or None),
                "extractionSource": source,
                "confirmed": bool(item.get("confirmed", True)),
                "rawText": (item.get("rawText") or item.get("raw_text") or None),
            }
        )
    return cleaned, None


@bp.post("/evaluate")
def evaluate():
    """提交答案并执行规则评估 + 知识检索（API-HA-06）。

    请求体：{"recordId": str, "answers": {...}, "symptoms": [...]}

    规则引擎产出的风险等级是最终结果；本接口不调用大模型，模型解释在报告接口中生成。
    """
    if not Config.ASSESSMENT_ENABLED:
        return _disabled()

    payload = request.get_json(silent=True) or {}
    record_id = (payload.get("recordId") or "").strip()
    if not record_id:
        return fail("recordId 不能为空", code="INVALID_PARAMS")

    symptoms, symptom_error = _normalize_symptoms(payload.get("symptoms"))
    if symptom_error:
        return fail(symptom_error, code="INVALID_PARAMS")

    try:
        record = repository.get_record(record_id)
    except repository.RepositoryError as exc:
        return fail(str(exc), code="REPOSITORY_ERROR")
    if record is None:
        return fail(f"评估记录不存在：{record_id}", code="RECORD_NOT_FOUND")

    session_id = session_service.get_session_id()
    if not session_id or record["sessionId"] != session_id:
        return fail("无权访问该评估记录", code="FORBIDDEN")

    try:
        rule_result = health_rule_engine.evaluate(record["assessmentType"], payload.get("answers"))
    except health_rule_engine.RuleEngineError as exc:
        return fail(str(exc), code="RULE_ENGINE_ERROR")
    except questionnaire_service.QuestionnaireError as exc:
        return fail(str(exc), code="QUESTIONNAIRE_NOT_FOUND")

    if rule_result["status"] == "incomplete":
        message = questionnaire_service.format_missing(
            record["assessmentType"], rule_result["missingQuestions"]
        )
        return fail(message, code="INVALID_ANSWERS")

    if rule_result["status"] == "evaluated":
        try:
            knowledge = health_knowledge_service.collect(
                record["assessmentType"], symptoms, rule_result.get("answersUsed")
            )
        except Exception as exc:  # noqa: BLE001 检索失败不得伪造证据
            knowledge = {
                "graph": {"available": False, "facts": [], "note": None},
                "text": {"available": False, "evidence": [], "insufficient": True},
                "coverage": {"graphCovered": False, "textCovered": False, "notes": []},
                "errors": [{"service": "unknown", "message": str(exc)}],
                "retrievedAt": None,
            }
    else:
        knowledge = {
            "graph": {"available": False, "facts": [], "note": None},
            "text": {"available": False, "evidence": [], "insufficient": True},
            "coverage": {
                "graphCovered": False,
                "textCovered": False,
                "notes": ["当前评估不适用（人群或排除条件不满足），未进行知识检索。"],
            },
            "errors": [],
            "retrievedAt": None,
        }

    risk_level = rule_result["riskLevel"] or "not_applicable"
    try:
        repository.save_answers(
            record_id,
            [
                {"questionId": question_id, "value": value}
                for question_id, value in (rule_result.get("answersUsed") or {}).items()
            ],
        )
        repository.save_symptoms(record_id, symptoms or [])
        repository.save_report(record_id, risk_level, rule_result, knowledge)
        repository.update_record(
            record_id,
            status="evaluated",
            questionnaire_version=rule_result["questionnaireVersion"],
            rule_version=rule_result["ruleVersion"],
        )
    except repository.RepositoryError as exc:
        return fail(str(exc), code="REPOSITORY_ERROR")

    knowledge_available = bool(
        knowledge["graph"]["available"] or knowledge["text"]["available"]
    )
    return success(
        {
            "recordId": record_id,
            "status": rule_result["status"],
            "riskLevel": rule_result["riskLevel"],
            "rule": rule_result,
            "knowledge": knowledge,
            "knowledgeAvailable": knowledge_available,
            "next": "/health-assessment/report/" + record_id,
        },
        message="评估已完成" if rule_result["status"] == "evaluated" else "评估已完成（不适用）",
    )


@bp.post("/symptoms/extract")
def extract_symptoms():
    """自然语言症状 → 结构化症状（API-HA-07）。

    请求体：{"text": str, "diseaseId": str|null}
    返回的 ``symptoms[*].confirmed`` 恒为 False，必须由用户确认或修改后再提交评估。
    """
    if not Config.ASSESSMENT_ENABLED:
        return _disabled()

    payload = request.get_json(silent=True) or {}
    text = (payload.get("text") or payload.get("description") or "").strip()
    disease_id = (payload.get("diseaseId") or "").strip() or None
    if disease_id:
        try:
            if config_loader.get_project(disease_id) is None:
                return fail(f"评估项目不存在：{disease_id}", code="DISEASE_NOT_FOUND")
        except config_loader.ConfigError as exc:
            return fail(str(exc), code="CONFIG_ERROR")

    try:
        result = symptom_extraction_service.extract(text)
    except symptom_extraction_service.SymptomExtractionError as exc:
        return fail(str(exc), code="INVALID_PARAMS")

    result["diseaseId"] = disease_id
    result["maxTextLength"] = Config.ASSESSMENT_MAX_TEXT_LENGTH
    message = "症状提取完成" if result.get("llmStatus") == "ok" else "症状提取已降级，请手动核对"
    return success(result, message=message)


@bp.get("/report/<record_id>")
def report(record_id: str):
    """获取评估报告（API-HA-08）。

    首次请求会调用模型生成解释段落并缓存；``?regenerate=1`` 可强制重新生成。
    风险等级始终取自规则引擎结果。
    """
    if not Config.ASSESSMENT_ENABLED:
        return _disabled()

    try:
        record = repository.get_record(record_id)
    except repository.RepositoryError as exc:
        return fail(str(exc), code="REPOSITORY_ERROR")
    if record is None:
        return fail(f"评估记录不存在：{record_id}", code="RECORD_NOT_FOUND")

    session_id = session_service.get_session_id()
    if not session_id or record["sessionId"] != session_id:
        return fail("无权访问该评估记录", code="FORBIDDEN")

    force = request.args.get("regenerate") in ("1", "true", "yes")
    try:
        data = health_report_service.build(record, force=force)
    except health_report_service.ReportError as exc:
        return fail(str(exc), code="REPORT_NOT_READY")
    except repository.RepositoryError as exc:
        return fail(str(exc), code="REPOSITORY_ERROR")

    return success(data)


@bp.get("/history")
def history():
    """获取历史评估记录（API-HA-09），按匿名会话隔离。"""
    if not Config.ASSESSMENT_ENABLED:
        return _disabled()

    session_id = session_service.get_session_id()
    if not session_id:
        return success(
            {
                "records": [],
                "total": 0,
                "limit": 0,
                "offset": 0,
                "sessionId": None,
                "limitations": SESSION_LIMITATIONS,
            }
        )

    try:
        limit = int(request.args.get("limit", 20))
        offset = int(request.args.get("offset", 0))
    except ValueError:
        return fail("limit 与 offset 必须是整数", code="INVALID_PARAMS")
    limit = max(1, min(limit, 100))
    offset = max(0, offset)

    try:
        records = repository.list_records(session_id, limit=limit, offset=offset)
        total = repository.count_records(session_id)
        items = [_history_item(record) for record in records]
    except repository.RepositoryError as exc:
        return fail(str(exc), code="REPOSITORY_ERROR")

    return success(
        {
            "records": items,
            "total": total,
            "limit": limit,
            "offset": offset,
            "sessionId": session_id,
            "limitations": SESSION_LIMITATIONS,
        }
    )


def _history_item(record: dict) -> dict:
    project = config_loader.get_project(record["assessmentType"]) or {}
    report = repository.get_report(record["id"])
    return {
        "recordId": record["id"],
        "assessmentType": record["assessmentType"],
        "diseaseName": project.get("name"),
        "shortName": project.get("shortName"),
        "status": record["status"],
        "riskLevel": report["riskLevel"] if report else None,
        "levelLabel": (report["ruleResult"].get("levelLabel") if report else None),
        "createdAt": record["createdAt"],
        "updatedAt": record["updatedAt"],
        "questionnaireVersion": record["questionnaireVersion"],
        "ruleVersion": record["ruleVersion"],
    }


@bp.delete("/history/<record_id>")
def delete_history(record_id: str):
    """删除一条历史评估记录（API-HA-10），仅限同一匿名会话。"""
    if not Config.ASSESSMENT_ENABLED:
        return _disabled()

    try:
        record = repository.get_record(record_id)
    except repository.RepositoryError as exc:
        return fail(str(exc), code="REPOSITORY_ERROR")
    if record is None:
        return fail(f"评估记录不存在：{record_id}", code="RECORD_NOT_FOUND")

    session_id = session_service.get_session_id()
    if not session_id or record["sessionId"] != session_id:
        return fail("无权删除该评估记录", code="FORBIDDEN")

    try:
        deleted = repository.delete_record(record_id, session_id)
    except repository.RepositoryError as exc:
        return fail(str(exc), code="REPOSITORY_ERROR")
    if not deleted:
        return fail(f"评估记录不存在：{record_id}", code="RECORD_NOT_FOUND")
    return success({"recordId": record_id, "deleted": True}, message="记录已删除")


@bp.get("/session")
def session_info():
    """获取（或创建）匿名评估会话（API-HA-03）。

    前端在进入评估流程时调用一次，服务端通过 HttpOnly Cookie 下发会话标识。
    """
    if not Config.ASSESSMENT_ENABLED:
        return _disabled()

    session_id, is_new = session_service.ensure_session_id()
    try:
        record_count = repository.count_records(session_id)
    except repository.RepositoryError as exc:
        return fail(str(exc), code="REPOSITORY_ERROR")

    response = success(
        {
            "sessionId": session_id,
            "isNew": is_new,
            "recordCount": record_count,
            "expiresInDays": Config.ASSESSMENT_SESSION_DAYS,
            "limitations": SESSION_LIMITATIONS,
        }
    )
    if is_new:
        session_service.attach_cookie(response, session_id)
    return response


@bp.get("/health")
def module_health():
    """模块自检（供联调与测试使用，不替代 /api/health）。"""
    if not Config.ASSESSMENT_ENABLED:
        return _disabled()
    try:
        projects = config_loader.list_projects()
        schema = repository.schema_version()
    except config_loader.ConfigError as exc:
        return fail(str(exc), code="CONFIG_ERROR")
    except repository.RepositoryError as exc:
        return fail(str(exc), code="REPOSITORY_ERROR")

    return success(
        {
            "enabled": True,
            "diseaseCount": len(projects),
            "dbSchemaVersion": schema,
            "questionnairesReady": [p["id"] for p in projects if p["questionnaireReady"]],
            "rulesReady": [p["id"] for p in projects if p["rulesReady"]],
            "client": request.headers.get("User-Agent", "")[:120],
        }
    )
