"""健康评估解释报告。

职责边界：
- **规则结果不可被模型改写**：``riskLevel`` 来自 ``report.ruleResult``（规则引擎输出），
  模型只负责生成第 4、5、7 段的解释性文字，且提示词中明确禁止更改等级；
- 报告结构固定为九段（需求说明书第八章），其中概况、症状、规则结果、来源、
  就医提示、免责声明由系统按结构化数据生成，不经过模型；
- 模型调用失败或返回非法 JSON 时，报告仍然可用：解释段落标注「模型解释不可用」，
  绝不编造内容；状态写入 ``llm_status``；
- 证据缺失（知识检索失败）时，来源段明确写「未检索到可用依据」。
"""

import json
import re
from datetime import datetime

from app.services import llm_client
from app.services.health import config_loader, repository
from app.services.llm_client import LLMError

REPORT_VERSION = "1.0.0-demo"
MAX_FACTS_IN_PROMPT = 10
MAX_EVIDENCE_IN_PROMPT = 5

SYSTEM_PROMPT = (
    "你是医学科普解释助手。你只能依据给定的结构化信息解释筛查结果，"
    "不得作出诊断，不得修改或重新判定风险等级，不得编造医学来源或图谱关系，"
    "不得推荐处方药或给出个体化剂量。必须只输出 JSON。"
)

_JSON_BLOCK = re.compile(r"\{.*\}", re.S)


class ReportError(Exception):
    """报告无法生成（记录未评估、报告不存在等）。"""


def build(record: dict, force: bool = False) -> dict:
    """返回报告数据；必要时调用模型生成解释并缓存。"""
    record_id = record["id"]
    report = repository.get_report(record_id)
    if report is None:
        raise ReportError("该评估尚未完成规则评估，暂无报告")

    rule_result = report["ruleResult"]
    knowledge = report["evidence"]
    symptoms = repository.get_symptoms(record_id)
    answers = repository.get_answers(record_id)

    cached = report["reportContent"]
    # 只有首次生成或显式要求重新生成时才调用模型；
    # 模型失败后的缓存会保留，避免每次打开报告都重复等待并重复失败。
    needs_generation = force or cached is None

    if needs_generation and rule_result.get("status") == "evaluated":
        llm_part, llm_status, llm_error = _generate_llm(record, rule_result, knowledge, symptoms)
        content = _compose(record, rule_result, knowledge, symptoms, llm_part, llm_status, llm_error)
        repository.update_report_content(record_id, content, llm_status, llm_error)
        report["reportContent"] = content
        report["llmStatus"] = llm_status
        report["llmError"] = llm_error
        if llm_status == "ok":
            repository.update_record(record_id, status="reported")
    elif cached is None:
        # 不适用人群等场景：不调用模型，直接按结构化数据生成
        content = _compose(record, rule_result, knowledge, symptoms, None, "not_called", None)
        repository.update_report_content(record_id, content, "pending", None)
        report["reportContent"] = content

    project = config_loader.get_project(record["assessmentType"]) or {}

    return {
        "record": record,
        "disease": {
            "id": record["assessmentType"],
            "name": project.get("name"),
            "shortName": project.get("shortName"),
            "statusLabel": project.get("statusLabel"),
        },
        "userInput": {
            "age": record.get("age"),
            "sex": record.get("sex"),
            "duration": record.get("duration"),
            "symptoms": symptoms,
        },
        "answers": answers,
        "rule": rule_result,
        "knowledge": knowledge,
        "report": {
            "version": REPORT_VERSION,
            "llmStatus": report["llmStatus"],
            "llmError": report["llmError"],
            "sections": report["reportContent"]["sections"],
            "generatedAt": report["reportContent"]["generatedAt"],
        },
        "disclaimer": rule_result.get("disclaimer"),
    }


# ---------------------------------------------------------------------------
# 模型解释
# ---------------------------------------------------------------------------

def _build_prompt(record: dict, rule: dict, knowledge: dict, symptoms: list[dict],
                  strict: bool = False) -> str:
    graph = knowledge.get("graph") or {}
    text = knowledge.get("text") or {}

    lines = [
        "请依据以下结构化信息，为一次健康风险筛查结果写解释。",
        "",
        "【评估项目】" + str(rule.get("diseaseId")),
        "【规则引擎结果（不可更改）】"
        f"等级={rule.get('riskLevel')}（{rule.get('levelLabel')}）"
        f"，得分={rule.get('score')}/{rule.get('maxScore')}"
        f"，命中评分条目={len(rule.get('hits') or [])}"
        f"，危险信号={len(rule.get('redFlags') or [])}",
        "【规则给出的结论】" + str(rule.get("summary") or ""),
        "【规则给出的建议】" + str(rule.get("advice") or ""),
    ]

    if rule.get("hits"):
        lines.append("【命中的评分条目】")
        lines += [f"- {hit['ruleName']}（{hit['points']} 分）" for hit in rule["hits"]]

    if rule.get("redFlags"):
        lines.append("【危险信号】")
        lines += [f"- {flag['description']}：{flag.get('advice')}" for flag in rule["redFlags"]]

    if symptoms:
        lines.append("【用户描述的症状】")
        for symptom in symptoms[:10]:
            extra = "，".join(
                str(value) for value in (symptom.get("duration"), symptom.get("frequency"),
                                         symptom.get("severity")) if value
            )
            lines.append(f"- {symptom['symptomName']}" + (f"（{extra}）" if extra else ""))

    facts = graph.get("facts") or []
    if facts:
        lines.append("【知识图谱检索到的关系（只表示知识库中的关联）】")
        lines += [f"- {item['fact']}" for item in facts[:MAX_FACTS_IN_PROMPT]]
    else:
        lines.append("【知识图谱】本次未检索到相关结构化关系。")

    evidence = text.get("evidence") or []
    if evidence:
        lines.append("【医学文本片段（只能引用这些内容与来源）】")
        for index, item in enumerate(evidence[:MAX_EVIDENCE_IN_PROMPT], 1):
            lines.append(
                f"[证据{index}]《{item.get('title')}》（{item.get('sourceName')}）{item.get('content')}"
            )
    else:
        lines.append("【医学文本】本次未检索到可用文本依据。")

    lines += [
        "",
        "请输出 JSON，且只输出 JSON：",
        '{"interpretation": "对结果的解释（150–300 字）",'
        ' "knowledge": "与本次评估相关的医学知识（150–300 字，只能基于上面的图谱关系与文本片段）",'
        ' "suggestions": ["后续健康管理建议 1", "建议 2", "建议 3"]}',
        "",
        "硬性要求：",
        "1. 不得修改上面的风险等级，也不要给出你自己的等级判断；",
        "2. 不得编造来源、指南名称、文献或图谱关系；证据为空时明确说明缺依据；",
        "3. 不得使用「确诊」「患有」「就是」等确定性诊断表述；",
        "4. 不得推荐处方药，不得给出个体化用药剂量；",
        "5. 涉及需要就医的情况时，明确建议就医，不要淡化危险信号。",
    ]
    if strict:
        lines.append("6. 上一次输出不是合法 JSON，这次必须输出一个 JSON 对象，不要加代码块标记。")
    return "\n".join(lines)


def _generate_llm(record: dict, rule: dict, knowledge: dict,
                  symptoms: list[dict]) -> tuple[dict | None, str, str | None]:
    """调用模型生成解释，返回 (内容, llm_status, 错误信息)。"""
    payload = None
    for strict in (False, True):
        try:
            raw = llm_client.chat(
                _build_prompt(record, rule, knowledge, symptoms, strict=strict),
                system_prompt=SYSTEM_PROMPT,
                temperature=0.2,
                max_tokens=1500,
            )
        except LLMError as exc:
            return None, "unavailable", f"模型调用失败：{exc}"

        payload = _parse(raw)
        if payload is not None:
            return payload, "ok", None

    return None, "unavailable", "模型未返回合法的 JSON 解释内容"


def _parse(raw: str) -> dict | None:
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
    if not isinstance(payload.get("interpretation"), str):
        return None
    if not isinstance(payload.get("knowledge"), str):
        return None
    suggestions = payload.get("suggestions")
    if suggestions is not None and not isinstance(suggestions, list):
        return None
    return {
        "interpretation": payload["interpretation"].strip(),
        "knowledge": payload["knowledge"].strip(),
        "suggestions": [str(item).strip() for item in (suggestions or []) if str(item).strip()],
    }


# ---------------------------------------------------------------------------
# 报告组装（九段固定结构）
# ---------------------------------------------------------------------------

def _compose(record: dict, rule: dict, knowledge: dict, symptoms: list[dict],
             llm_part: dict | None, llm_status: str, llm_error: str | None) -> dict:
    graph = knowledge.get("graph") or {}
    text = knowledge.get("text") or {}
    generated_at = datetime.now().isoformat(timespec="seconds")

    sections = [
        _section("overview", "本次评估概况", "system", _overview_text(record, rule)),
        _section("symptoms", "用户症状汇总", "user", _symptoms_text(symptoms)),
        _section(
            "ruleResult",
            "规则筛查结果",
            "rule",
            _rule_text(rule),
            items=_rule_items(rule),
        ),
        _section(
            "interpretation",
            "结果解释",
            "llm",
            _interpretation_text(llm_part, llm_status, llm_error, rule),
            available=llm_status == "ok",
        ),
        _section(
            "knowledge",
            "相关医学知识",
            "graph+llm",
            _knowledge_text(llm_part, llm_status, graph, text),
            items=[item["fact"] for item in (graph.get("facts") or [])],
            available=bool(graph.get("facts")) or llm_status == "ok",
        ),
        _section("sources", "医学证据来源", "evidence", _sources_text(knowledge, rule),
                 items=_source_items(knowledge)),
        _section(
            "advice",
            "后续健康管理建议",
            "rule+llm",
            _advice_text(llm_part, rule, llm_status),
            items=(llm_part or {}).get("suggestions") or [],
        ),
        _section("visit", "就医提示", "rule", _visit_text(rule, knowledge)),
        _section("disclaimer", "免责声明", "system", _disclaimer_text(rule)),
    ]

    return {
        "version": REPORT_VERSION,
        "generatedAt": generated_at,
        "llmStatus": llm_status,
        "llmError": llm_error,
        "sections": sections,
    }


def _section(key: str, title: str, source: str, content: str,
             items: list | None = None, available: bool = True) -> dict:
    return {
        "key": key,
        "title": title,
        "source": source,
        "content": content,
        "items": items or [],
        "available": available,
    }


def _overview_text(record: dict, rule: dict) -> str:
    return (
        f"评估项目：{rule.get('diseaseId')}；评估时间：{record.get('createdAt')}；"
        f"问卷版本：{rule.get('questionnaireVersion')}；规则版本：{rule.get('ruleVersion')}；"
        f"规则状态：{rule.get('statusLabel') or '演示规则'}。"
    )


def _symptoms_text(symptoms: list[dict]) -> str:
    if not symptoms:
        return "本次未填写结构化症状，评估仅依据问卷答案。"
    parts = []
    for symptom in symptoms:
        extra = "，".join(
            str(value) for value in (symptom.get("duration"), symptom.get("frequency"),
                                     symptom.get("severity")) if value
        )
        parts.append(symptom["symptomName"] + (f"（{extra}）" if extra else ""))
    return "用户确认的症状：" + "；".join(parts) + "。"


def _rule_text(rule: dict) -> str:
    if rule.get("status") == "not_applicable":
        return "本次评估不适用：" + str(rule.get("summary") or "")
    hits = rule.get("hits") or []
    text = (
        f"规则引擎判定：{rule.get('levelLabel')}（等级 {rule.get('riskLevel')}），"
        f"得分 {rule.get('score')}/{rule.get('maxScore')}，命中 {len(hits)} 条评分条目。"
    )
    if rule.get("redFlags"):
        text += f"同时命中 {len(rule['redFlags'])} 条危险信号，风险等级已按危险信号规则提升。"
    text += "该结果由规则引擎独立计算，模型输出不能修改此等级。"
    return text


def _rule_items(rule: dict) -> list[str]:
    items = [
        f"{hit['ruleName']}（+{hit['points']} 分，来源：{hit.get('source')}）"
        for hit in rule.get("hits") or []
    ]
    items += [f"危险信号：{flag['description']}" for flag in rule.get("redFlags") or []]
    items += [f"排除条件：{item['description']}" for item in rule.get("exclusions") or []]
    return items


def _interpretation_text(llm_part: dict | None, llm_status: str,
                         llm_error: str | None, rule: dict) -> str:
    if llm_part and llm_status == "ok":
        return llm_part["interpretation"]
    if llm_status == "unavailable":
        return (
            "本次未能生成模型解释（" + str(llm_error or "模型不可用") + "）。"
            "以下为规则引擎给出的结论：" + str(rule.get("summary") or "")
        )
    return str(rule.get("summary") or "")


def _knowledge_text(llm_part: dict | None, llm_status: str,
                    graph: dict, text: dict) -> str:
    if llm_part and llm_status == "ok":
        return llm_part["knowledge"]
    if not graph.get("facts") and not text.get("evidence"):
        return "本次未检索到可用的医学知识依据，报告不提供相关医学知识解释。"
    return (
        "本次未能生成模型解释，以下为检索到的原始知识条目："
        + "；".join(item["fact"] for item in (graph.get("facts") or [])[:6])
    )


def _sources_text(knowledge: dict, rule: dict) -> str:
    sources = _source_items(knowledge)
    rule_sources = [item.get("name") for item in rule.get("sources") or [] if item.get("name")]

    parts = []
    if sources:
        parts.append("检索证据来源：" + "、".join(sources))
    else:
        parts.append("本次未检索到可用的检索证据（图谱与文本证据均为空或服务不可用）")
    if rule_sources:
        parts.append("规则配置来源：" + "、".join(dict.fromkeys(rule_sources)))
    return "；".join(parts) + "。来源链接见 evidence.sources 字段。"


def _source_items(knowledge: dict) -> list[str]:
    items: list[str] = []
    for section in ("graph", "text"):
        for source in (knowledge.get(section) or {}).get("sources") or []:
            name = source.get("name")
            if name and name not in items:
                items.append(name)
    return items


def _advice_text(llm_part: dict | None, rule: dict, llm_status: str) -> str:
    rule_advice = str(rule.get("advice") or "")
    if llm_part and llm_status == "ok" and llm_part.get("suggestions"):
        return rule_advice + " " + "；".join(llm_part["suggestions"])
    return rule_advice or "请结合筛查结果与自身情况，必要时咨询医生。"


def _visit_text(rule: dict, knowledge: dict) -> str:
    flags = rule.get("redFlags") or []
    if flags:
        return (
            "已触发危险信号，请优先按以下提示处理："
            + " ".join(str(flag.get("advice") or flag.get("description")) for flag in flags)
        )
    if rule.get("status") == "not_applicable":
        return (
            "当前情况不适用本问卷，未进行风险评分。"
            + str(rule.get("advice") or "建议直接就医咨询。")
        )
    level = rule.get("riskLevel")
    if level in ("high", "very_high", "urgent"):
        return "筛查结果提示风险较高，建议近期到相应专科门诊就诊，由医生进一步评估。"
    if level == "moderate":
        return "筛查结果提示存在一定风险，建议关注症状变化，必要时就诊。"
    return "本次未触发需要紧急就医的警示信号；若症状加重或出现新的不适，请及时就医。"


def _disclaimer_text(rule: dict) -> str:
    base = rule.get("disclaimer") or "本报告不是医学诊断。"
    return (
        base
        + " 筛查等级由规则引擎计算，模型仅生成解释性文字，不改变等级。"
        "本系统为课程演示原型，规则与问卷均为演示版本，未经临床验证。"
    )
