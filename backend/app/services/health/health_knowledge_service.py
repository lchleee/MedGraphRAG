"""健康评估的医学证据检索。

设计约束：
- **复用**既有 ``graph_service``（Neo4j）与 ``retrieval_service``（ChromaDB），
  不新建知识图谱、不重建向量库、不重复实现检索逻辑；
- 检索失败时返回 ``errors`` 与 ``available=False``，由报告明确说明「缺少医学依据」，
  绝不编造引用；
- 检索结果只作为「相关性证据」展示，不能当作患病证据（字段名与文案均体现这一点）。

输出结构同时供报告页（C、D 区块）与报告生成提示词使用。
"""

from datetime import datetime

from app.services import entity_matcher, graph_service, retrieval_service
from app.services.graph_service import GraphServiceError
from app.services.health import config_loader
from app.services.qa_service import ENTITY_TYPE_LABELS, RELATION_LABELS, SCORE_THRESHOLD
from app.services.retrieval_service import RetrievalServiceError

TEXT_TOP_K = 5
MAX_FACTS = 30
MAX_RELATED_DISEASES = 8


def collect(disease_id: str, symptoms: list[dict] | None = None,
            answers: dict | None = None) -> dict:
    """检索某个评估项目的图谱与文本证据。

    Args:
        disease_id: 评估项目 ID（migraine / insomnia / gerd）。
        symptoms: 用户确认后的结构化症状（可含 graphEntityId 与 symptomName）。
        answers: 问卷答案（用于补充检索关键词，可为空）。
    """
    project = config_loader.get_project(disease_id)
    if project is None:
        raise ValueError(f"评估项目不存在：{disease_id}")

    symptoms = symptoms or []
    errors: list[dict] = []
    notes: list[str] = []

    graph_part = _collect_graph(project, symptoms, errors, notes)
    text_part = _collect_text(project, symptoms, answers, graph_part, errors, notes)

    coverage = {
        "graphCovered": graph_part["available"] and bool(graph_part["facts"]),
        "textCovered": text_part["available"] and not text_part["insufficient"],
        "notes": notes,
    }

    return {
        "graph": graph_part,
        "text": text_part,
        "coverage": coverage,
        "errors": errors,
        "retrievedAt": datetime.now().isoformat(timespec="seconds"),
        "dataBoundary": "图谱关系与文本片段只表示该主题在知识库中的关联描述，不能作为个人患病证据。",
    }


# ---------------------------------------------------------------------------
# 图谱检索
# ---------------------------------------------------------------------------

def _collect_graph(project: dict, symptoms: list[dict], errors: list[dict],
                   notes: list[str]) -> dict:
    part = {
        "available": True,
        "disease": None,
        "facts": [],
        "relatedDiseases": [],
        "matchedSymptoms": [],
        "unmatchedSymptoms": [],
        "sources": [],
        "note": project["graph"].get("note"),
    }

    graph_disease_id = project["graph"].get("diseaseId")
    try:
        if graph_disease_id:
            center = graph_service.GraphService.node_detail(graph_disease_id)
            part["disease"] = center
            neighbor_result = graph_service.GraphService.neighbors(graph_disease_id)
            if neighbor_result:
                _append_facts(part, neighbor_result, center)

        # 通过症状反查「与该症状存在图谱关联的其他疾病」。
        # 只在两种情况下反查，避免把泛化症状（如「乏力」）关联的上百种疾病全部展示：
        # 1) 该评估项目在图谱中没有疾病节点（失眠）：用第一个锚点症状；
        # 2) 用户确认的症状本身是该项目锚点症状。
        for symptom_id in _reverse_lookup_ids(project, symptoms, graph_disease_id):
            neighborhood = graph_service.GraphService.neighbors(symptom_id)
            if not neighborhood:
                continue
            symptom_name = neighborhood["source"]["name_zh"]
            for neighbor in neighborhood["neighbors"]:
                node = neighbor["node"]
                if node["type"] != "Disease":
                    continue
                entry = {
                    "id": node["id"],
                    "name": node["name_zh"],
                    "viaSymptom": symptom_name,
                    "viaSymptomId": neighborhood["source"]["id"],
                    "relation": neighbor["relType"],
                }
                if entry not in part["relatedDiseases"]:
                    part["relatedDiseases"].append(entry)

                fact = f"{node['name_zh']}（疾病） —{RELATION_LABELS.get(neighbor['relType'], neighbor['relType'])}→ {symptom_name}"
                if len(part["facts"]) < MAX_FACTS and not any(
                    item["fact"] == fact for item in part["facts"]
                ):
                    part["facts"].append(
                        {
                            "fact": fact,
                            "relType": neighbor["relType"],
                            "relLabel": RELATION_LABELS.get(neighbor["relType"], neighbor["relType"]),
                            "from": node["name_zh"],
                            "to": symptom_name,
                            "nodeType": "Disease",
                            "nodeId": node["id"],
                        }
                    )
                    source = {"name": node.get("source_name"), "url": node.get("source_url")}
                    if source["name"] and source not in part["sources"]:
                        part["sources"].append(source)
    except GraphServiceError as exc:
        errors.append({"service": "neo4j", "message": getattr(exc, "detail", str(exc))})
        part["available"] = False
        notes.append("知识图谱当前不可用，报告中的图谱关联信息缺失。")
        return part

    # 用户症状与图谱实体的匹配情况
    for symptom in symptoms:
        entity_id = symptom.get("graphEntityId")
        name = symptom.get("symptomName") or symptom.get("rawText") or ""
        if entity_id:
            part["matchedSymptoms"].append(
                {"symptomName": name, "entityId": entity_id, "matchedBy": "已有实体"}
            )
            continue
        matches = entity_matcher.match_entities(name) if name else []
        if matches:
            for match in matches:
                part["matchedSymptoms"].append(
                    {
                        "symptomName": name,
                        "entityId": match["entity_id"],
                        "entityType": match["entity_type"],
                        "matchedBy": f"别名「{match['alias']}」",
                    }
                )
        else:
            part["unmatchedSymptoms"].append(name)

    if not graph_disease_id:
        notes.append(project["graph"].get("note") or "该评估项目在知识图谱中没有对应疾病节点。")
    if len(part["relatedDiseases"]) > MAX_RELATED_DISEASES:
        part["relatedDiseases"] = part["relatedDiseases"][:MAX_RELATED_DISEASES]
        notes.append(f"相关疾病较多，仅展示前 {MAX_RELATED_DISEASES} 条。")
    if part["relatedDiseases"]:
        notes.append(
            "「相关疾病」来自症状反查，只表示知识库中的关联，不代表用户患有这些疾病。"
        )
    if not part["facts"]:
        notes.append("知识图谱未检索到与该评估项目直接相关的结构化关系。")

    return part


def _reverse_lookup_ids(project: dict, symptoms: list[dict],
                        graph_disease_id: str | None) -> list[str]:
    """确定需要做「症状 → 疾病」反查的症状实体。

    只反查项目的**首个锚点症状**（偏头痛＝头痛、失眠＝失眠、反流＝反酸），并且：

    - 有疾病节点的项目：仅当用户确认了该症状时才反查；
    - 无疾病节点的项目（失眠）：始终用该症状提供关联背景。

    不对「乏力」「注意力不集中」等泛化症状做反查，否则一次评估会列出数十种疾病，
    既无解释价值又容易造成误导。
    """
    anchors = project["graph"].get("anchorSymptomIds") or []
    if not anchors:
        return []

    primary = anchors[0]
    if graph_disease_id:
        reported = any(symptom.get("graphEntityId") == primary for symptom in symptoms)
        return [primary] if reported else []
    return [primary]


def _append_facts(part: dict, neighbor_result: dict, center: dict | None) -> None:
    source = center or neighbor_result["source"]
    center_name = source["name_zh"]
    for neighbor in neighbor_result["neighbors"]:
        if len(part["facts"]) >= MAX_FACTS:
            return
        node = neighbor["node"]
        rel_label = RELATION_LABELS.get(neighbor["relType"], neighbor["relType"])
        node_label = ENTITY_TYPE_LABELS.get(node["type"], node["type"])
        if neighbor["direction"] == "outgoing":
            fact = f"{center_name} —{rel_label}→ {node['name_zh']}（{node_label}）"
        else:
            fact = f"{node['name_zh']}（{node_label}） —{rel_label}→ {center_name}"

        if any(item["fact"] == fact for item in part["facts"]):
            continue

        part["facts"].append(
            {
                "fact": fact,
                "relType": neighbor["relType"],
                "relLabel": rel_label,
                "from": center_name,
                "to": node["name_zh"],
                "nodeType": node["type"],
                "nodeId": node["id"],
            }
        )
        entry = {"name": node.get("source_name"), "url": node.get("source_url")}
        if entry["name"] and entry not in part["sources"]:
            part["sources"].append(entry)


# ---------------------------------------------------------------------------
# 文本检索
# ---------------------------------------------------------------------------

def _collect_text(project: dict, symptoms: list[dict], answers: dict | None,
                  graph_part: dict, errors: list[dict], notes: list[str]) -> dict:
    query = _build_query(project, symptoms, graph_part)
    part = {
        "available": True,
        "insufficient": False,
        "query": query,
        "evidence": [],
        "sources": [],
        "threshold": SCORE_THRESHOLD,
    }

    try:
        items = retrieval_service.search(query, top_k=TEXT_TOP_K)
    except RetrievalServiceError as exc:
        errors.append({"service": "chromadb", "message": getattr(exc, "detail", str(exc))})
        part["available"] = False
        part["insufficient"] = True
        notes.append("医学文本检索当前不可用，报告中缺少文本参考依据。")
        return part

    usable = [item for item in items if item["score"] >= SCORE_THRESHOLD]
    part["insufficient"] = not usable
    for item in usable or items[:1]:
        part["evidence"].append(
            {
                "chunkId": item["chunk_id"],
                "title": item.get("title"),
                "content": item["content"],
                "score": item["score"],
                "documentId": item.get("document_id"),
                "sourceName": item.get("source_name"),
                "sourceUrl": item.get("source_url"),
            }
        )
        source = {"name": item.get("source_name"), "url": item.get("source_url")}
        if source["name"] and source not in part["sources"]:
            part["sources"].append(source)

    if part["insufficient"]:
        notes.append(
            "文本知识库未检索到相似度足够的医学片段，报告只展示最接近的参考片段并标注证据不足。"
        )
    return part


def _build_query(project: dict, symptoms: list[dict], graph_part: dict) -> str:
    parts = [project["name"], project["shortName"]]
    disease = graph_part.get("disease")
    if disease and disease.get("name_zh"):
        parts.append(disease["name_zh"])
    for symptom in symptoms[:6]:
        name = symptom.get("symptomName")
        if name:
            parts.append(name)
    if not symptoms:
        for match in graph_part.get("matchedSymptoms", [])[:4]:
            parts.append(match["symptomName"])
    parts.append("常见症状 就诊建议")
    return " ".join(dict.fromkeys(part for part in parts if part))
