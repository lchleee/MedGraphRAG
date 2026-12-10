"""知识图谱接口。

图谱数据来源于 data/imported/ 构建产物，经 import_to_neo4j.py 导入后，
由 graph_service 提供查询。接口路径与需求说明书 7.4 节保持一致。
"""

from flask import Blueprint, request

from app.services import graph_service
from app.services.graph_service import GraphServiceError
from app.utils.responses import fail, success

bp = Blueprint("graph", __name__, url_prefix="/api/graph")

VALID_TYPES = ("Disease", "Symptom", "Drug", "Examination")


@bp.get("/overview")
def overview():
    """图谱概览统计（API-03）。"""
    try:
        return success(graph_service.GraphService.overview())
    except GraphServiceError as exc:
        return fail(str(exc), code="GRAPH_UNAVAILABLE")


@bp.get("/search")
def search():
    """搜索图谱实体（API-04）。参数：keyword（必填）、type（可选）。"""
    keyword = (request.args.get("keyword") or "").strip()
    entity_type = (request.args.get("type") or "").strip() or None
    if not keyword:
        return fail("搜索关键词不能为空", code="INVALID_PARAMS")
    if entity_type and entity_type not in VALID_TYPES:
        return fail(f"实体类型必须是 {'、'.join(VALID_TYPES)} 之一", code="INVALID_PARAMS")
    try:
        return success({"results": graph_service.GraphService.search(keyword, entity_type)})
    except GraphServiceError as exc:
        return fail(str(exc), code="GRAPH_UNAVAILABLE")


@bp.get("/node/<node_id>")
def node_detail(node_id: str):
    """获取指定实体详情（API-05）。"""
    try:
        node = graph_service.GraphService.node_detail(node_id)
    except GraphServiceError as exc:
        return fail(str(exc), code="GRAPH_UNAVAILABLE")
    if node is None:
        return fail("实体不存在", code="NOT_FOUND")
    return success(node)


@bp.get("/neighbors/<node_id>")
def neighbors(node_id: str):
    """获取指定实体的邻居节点和关系（API-06）。"""
    try:
        result = graph_service.GraphService.neighbors(node_id)
    except GraphServiceError as exc:
        return fail(str(exc), code="GRAPH_UNAVAILABLE")
    if result is None:
        return fail("实体不存在或没有关联关系", code="NOT_FOUND")
    return success(result)


@bp.post("/path")
def path():
    """查询两个实体之间的关联路径（API-07，P1）。"""
    payload = request.get_json(silent=True) or {}
    source_id = (payload.get("sourceId") or "").strip()
    target_id = (payload.get("targetId") or "").strip()
    if not source_id or not target_id:
        return fail("sourceId 与 targetId 均不能为空", code="INVALID_PARAMS")
    try:
        result = graph_service.GraphService.path(source_id, target_id)
    except GraphServiceError as exc:
        return fail(str(exc), code="GRAPH_UNAVAILABLE")
    if result is None:
        return fail("两个实体之间不存在指定跳数内的关联路径", code="NOT_FOUND")
    return success(result)
