"""问答服务：统一调度 llm / rag / graphrag 三种问答方式。

- llm：不检索外部知识，直接调用大模型（基线对照）；
- rag：仅检索 ChromaDB 文本向量证据后生成回答；
- graphrag：先经别名词典识别问题中的实体，联合检索 Neo4j 图谱
  与 ChromaDB 文本证据后生成回答。

三种方式使用相同的系统提示词与生成参数，保证对照实验可解释。
"""

from app.services import citation_service, entity_matcher, graph_service, llm_client, retrieval_service
from app.services.graph_service import GraphServiceError
from app.services.retrieval_service import RetrievalServiceError

METHODS = ("llm", "rag", "graphrag")

QA_SYSTEM_PROMPT = (
    "你是医学知识问答助手，面向医学知识学习和一般信息查询场景。"
    "回答应优先依据检索到的证据；证据不足时明确说明资料不足，不得编造医学结论；"
    "不得根据症状描述作出疾病诊断，不得给出个人化用药或剂量建议；"
    "涉及药物使用、剂量、禁忌或治疗方案时，提示用户咨询专业医务人员。"
)

# 证据充分性阈值：文本证据余弦相似度低于该值视为不足
# （基于典型问题的实测校准：与问题相关的疾病片段余弦相似度约 0.67–0.86，
#   无关片段通常低于 0.65；Chinese medical 通用句式的语义基线偏高，故阈值取得较高）
SCORE_THRESHOLD = 0.675
RAG_TOP_K = 5
GRAPH_TOP_K = 4
# 消融实验：查询扩展时最多追加的别名数量，避免查询串过长
MAX_EXPAND_TERMS = 8

# 意图关键词 → 关注的图谱关系类型
INTENT_RULES = [
    (("症状", "表现", "征兆"), ("HAS_SYMPTOM",)),
    (("治疗", "用药", "吃什么药", "用什么药", "药物"), ("INDICATED_FOR",)),
    (("检查", "确诊", "诊断要做"), ("REQUIRES_TEST",)),
    (("并发症", "引起什么", "导致什么"), ("HAS_COMPLICATION",)),
]

# 证据面向使用者展示，关系类型与实体类型统一转为中文标签
RELATION_LABELS = {
    "HAS_SYMPTOM": "关联症状",
    "REQUIRES_TEST": "相关检查",
    "INDICATED_FOR": "适应证",
    "HAS_COMPLICATION": "可能并发症",
}
ENTITY_TYPE_LABELS = {
    "Disease": "疾病",
    "Symptom": "症状",
    "Drug": "药品",
    "Examination": "检查",
}


class QAError(Exception):
    """问答处理错误。"""


def ask(
    question: str,
    method: str,
    *,
    use_graph_facts: bool = True,
    filter_intent: bool = True,
    expand_query: bool = False,
    cite_graph_facts: bool = True,
) -> dict:
    """根据问答方式生成回答。

    Args:
        question: 用户问题。
        method: llm / rag / graphrag。
        use_graph_facts: 仅对 graphrag 生效；False 时不使用图谱结构化事实（消融实验用）。
        filter_intent: 仅对 graphrag 生效；False 时不按意图过滤邻居关系类型（消融实验用）。
        expand_query: 仅对 rag 生效；True 时用别名词典扩展检索查询（消融实验用）。
        cite_graph_facts: 仅对 graphrag 生效；True 时给图谱事实分配「图谱k」编号并写入提示词，
            使模型可以像引用文本证据一样引用图谱事实（默认开启）。
            置为 False 可复现对照实验主实验阶段的提示词口径（v1）。

    Web 接口只传 question 与 method，其余开关由脚本使用。

    Returns:
        包含 answer、method、evidence（每条带 evidence_id）、sources、
        insufficientEvidence、sentences（句子级证据对齐）、citationScheme 的字典。
    """
    question = (question or "").strip()
    if not question:
        raise QAError("问题不能为空")
    if method not in METHODS:
        raise QAError(f"不支持的问答方式：{method}")

    if method == "llm":
        return _ask_llm(question)
    if method == "rag":
        return _ask_rag(question, expand_query=expand_query)
    return _ask_graphrag(
        question,
        use_graph_facts=use_graph_facts,
        filter_intent=filter_intent,
        cite_graph_facts=cite_graph_facts,
    )


def _ask_llm(question: str) -> dict:
    try:
        answer = llm_client.chat(question, system_prompt=QA_SYSTEM_PROMPT)
    except llm_client.LLMError as exc:
        raise QAError(str(exc)) from exc
    return {
        "answer": answer,
        "method": "llm",
        "evidence": [],
        "sources": [],
        "insufficientEvidence": False,
        "sentences": [],
        "evidenceSupportRate": 0.0,
        "citationScheme": "none",
    }


def _ask_rag(question: str, expand_query: bool = False) -> dict:
    query = _expand_retrieval_query(question) if expand_query else question
    try:
        items = retrieval_service.search(query, top_k=RAG_TOP_K)
    except RetrievalServiceError as exc:
        raise QAError(str(exc)) from exc

    usable = [i for i in items if i["score"] >= SCORE_THRESHOLD]
    insufficient = not usable
    evidence_items = usable or items[:1]

    prompt = _build_text_prompt(question, evidence_items, insufficient)
    answer = _generate(prompt)

    evidence = []
    for rank, item in enumerate(evidence_items, 1):
        entry = _text_evidence(item)
        entry["evidence_id"] = f"证据{rank}"
        evidence.append(entry)
    sentences = citation_service.align(answer, evidence)

    return {
        "answer": answer,
        "method": "rag",
        "evidence": evidence,
        "sources": _collect_sources(evidence_items),
        "insufficientEvidence": insufficient,
        "sentences": sentences,
        "evidenceSupportRate": citation_service.support_rate(sentences),
        "evidenceCoverageRate": citation_service.coverage_rate(sentences),
        "citationScheme": "v1",
    }


def _ask_graphrag(
    question: str,
    use_graph_facts: bool = True,
    filter_intent: bool = True,
    cite_graph_facts: bool = True,
) -> dict:
    matched = _match_entities(question)
    relations = _intent_relations(question) if filter_intent else ()

    graph_facts: list[str] = []
    graph_sources: list[dict] = []
    if matched and use_graph_facts:
        try:
            for entity in matched:
                result = graph_service.GraphService.neighbors(entity["entity_id"])
                if result is None:
                    continue
                for nb in result["neighbors"]:
                    if relations and nb["relType"] not in relations:
                        continue
                    rel_label = RELATION_LABELS.get(nb["relType"], nb["relType"])
                    node_label = ENTITY_TYPE_LABELS.get(nb["node"]["type"], nb["node"]["type"])
                    center = result["source"]["name_zh"]
                    if nb["direction"] == "outgoing":
                        fact = f"{center} —{rel_label}→ {nb['node']['name_zh']}（{node_label}）"
                    else:
                        fact = f"{nb['node']['name_zh']}（{node_label}） —{rel_label}→ {center}"
                    if fact not in graph_facts:
                        graph_facts.append(fact)
                    src = {
                        "name": nb["node"]["source_name"],
                        "url": nb["node"]["source_url"],
                    }
                    if src["name"] and src not in graph_sources:
                        graph_sources.append(src)
        except GraphServiceError as exc:
            raise QAError(str(exc)) from exc

    try:
        text_items = retrieval_service.search(question, top_k=GRAPH_TOP_K)
    except RetrievalServiceError as exc:
        raise QAError(str(exc)) from exc
    usable_text = [i for i in text_items if i["score"] >= SCORE_THRESHOLD]

    insufficient = not graph_facts and not usable_text
    evidence_text_items = usable_text or text_items[:1]

    prompt = _build_fusion_prompt(
        question, graph_facts, evidence_text_items, insufficient, cite_graph_facts)
    answer = _generate(prompt)

    evidence: list[dict] = []
    for index, fact in enumerate(graph_facts, 1):
        evidence.append(
            {
                "evidence_id": f"图谱{index}",
                "type": "graph",
                "content": fact,
                "source_name": None,
                "source_url": None,
                "score": None,
            }
        )
    for rank, item in enumerate(evidence_text_items, 1):
        entry = _text_evidence(item, evidence_type="text")
        entry["evidence_id"] = f"证据{rank}"
        evidence.append(entry)

    sentences = citation_service.align(answer, evidence)

    return {
        "answer": answer,
        "method": "graphrag",
        "evidence": evidence,
        "sources": graph_sources + _collect_sources(evidence_text_items),
        "matchedEntities": [m["alias"] + "→" + m["entity_id"] for m in matched],
        "insufficientEvidence": insufficient,
        "sentences": sentences,
        "evidenceSupportRate": citation_service.support_rate(sentences),
        "evidenceCoverageRate": citation_service.coverage_rate(sentences),
        "citationScheme": "v2" if cite_graph_facts else "v1",
    }


def _generate(prompt: str) -> str:
    try:
        return llm_client.chat(prompt, system_prompt=QA_SYSTEM_PROMPT)
    except llm_client.LLMError as exc:
        raise QAError(str(exc)) from exc


# ---------------------------------------------------------------------------
# 实体识别与意图分析（别名词典匹配）
#
# 匹配实现已抽取到 services/entity_matcher.py，供 GraphRAG 问答与健康评估共用；
# 这里保留同名私有函数作为薄封装，调用方与错误类型保持不变。
# ---------------------------------------------------------------------------

def _load_alias_index() -> dict:
    """加载「中文别名 → 标准实体」索引（进程内缓存）。"""
    try:
        return entity_matcher.load_alias_index()
    except entity_matcher.EntityMatcherError as exc:
        raise QAError(str(exc)) from exc


def _match_entities(question: str) -> list[dict]:
    """在问题中扫描别名（按别名长度降序优先匹配），返回去重后的实体列表。"""
    try:
        return entity_matcher.match_entities(question)
    except entity_matcher.EntityMatcherError as exc:
        raise QAError(str(exc)) from exc


def _intent_relations(question: str) -> tuple[str, ...]:
    """根据问题关键词判断关注的图谱关系类型；无命中时返回空元组（不限）。"""
    for keywords, rels in INTENT_RULES:
        if any(k in question for k in keywords):
            return rels
    return ()


def _expand_retrieval_query(question: str) -> str:
    """用别名词典把问题中的别名扩展为标准名，仅用于 RAG 的检索查询（消融实验）。

    例：「中风发作时会有什么表现」→ 追加「脑卒中」，让只含规范名的文本片段可被召回。
    原始问题保持不变，仍作为生成阶段的提问。
    """
    try:
        matched = _match_entities(question)
        if not matched:
            return question
        index = _load_alias_index()
    except QAError:
        return question

    terms: list[str] = []
    for item in matched:
        entity_id = item["entity_id"]
        aliases = [alias for alias, info in index.items() if info["entity_id"] == entity_id]
        for alias in sorted(aliases, key=len, reverse=True)[:6]:
            if alias not in question and alias not in terms:
                terms.append(alias)
        if len(terms) >= MAX_EXPAND_TERMS:
            break
    return question + " " + " ".join(terms[:MAX_EXPAND_TERMS]) if terms else question


# ---------------------------------------------------------------------------
# 提示词构建
# ---------------------------------------------------------------------------

def _build_text_prompt(question: str, items: list[dict], insufficient: bool) -> str:
    lines = [f"用户问题：{question}", "", "以下是检索到的参考证据："]
    for rank, item in enumerate(items, 1):
        lines.append(f"[证据{rank}]（《{item['title']}》）{item['content']}")
    lines.append("")
    lines.append(_answer_requirement(insufficient))
    return "\n".join(lines)


def _build_fusion_prompt(question: str, graph_facts: list[str],
                         items: list[dict], insufficient: bool,
                         cite_graph_facts: bool = True) -> str:
    lines = [f"用户问题：{question}", ""]
    if graph_facts:
        lines.append("一、知识图谱检索到的结构化事实：")
        if cite_graph_facts:
            lines += [f"[图谱{index}] {fact}" for index, fact in enumerate(graph_facts, 1)]
        else:
            lines += [f"- {fact}" for fact in graph_facts]
        lines.append("")
    else:
        lines.append("一、知识图谱未检索到与问题直接相关的结构化事实。")
        lines.append("")
    if items:
        lines.append("二、文本知识库检索到的参考证据：")
        for rank, item in enumerate(items, 1):
            lines.append(f"[证据{rank}]（《{item['title']}》）{item['content']}")
        lines.append("")
    lines.append(_answer_requirement(insufficient, cite_graph_facts))
    return "\n".join(lines)


def _answer_requirement(insufficient: bool, cite_graph_facts: bool = True) -> str:
    if cite_graph_facts:
        req = ("请仅依据上述证据用中文回答，不得使用证据之外的医学知识补充关键结论；"
               "回答末尾用一行“依据：”列出所引用证据的编号，"
               "图谱事实写作「图谱k」，文本片段写作「证据k」（例如：依据：图谱1、证据2）。")
    else:
        req = ("请仅依据上述证据用中文回答，不得使用证据之外的医学知识补充关键结论；"
               "回答末尾用一行“依据：”列出所引用证据的编号。")
    if insufficient:
        req += ("当前证据可能不足以完整回答问题，请明确指出资料不足的部分，"
                "不要给出缺乏依据的确定性医学结论。")
    return req


# ---------------------------------------------------------------------------
# 证据与来源整理
# ---------------------------------------------------------------------------

def _text_evidence(item: dict, evidence_type: str = "text") -> dict:
    return {
        "type": evidence_type,
        "chunk_id": item["chunk_id"],
        "title": item["title"],
        "content": item["content"],
        "source_name": item.get("source_name"),
        "source_url": item.get("source_url"),
        "score": item["score"],
    }


def _collect_sources(items: list[dict]) -> list[dict]:
    sources: list[dict] = []
    for item in items:
        src = {"name": item.get("source_name"), "url": item.get("source_url")}
        if src["name"] and src not in sources:
            sources.append(src)
    return sources

