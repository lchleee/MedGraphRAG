"""Neo4j 图谱查询服务。

统一封装图谱概览、实体搜索、实体详情、邻居查询与路径查询，
供 API 层调用。查询均限制返回数量，避免无约束查询占用资源。
"""

from neo4j import GraphDatabase
from neo4j.exceptions import Neo4jError

from app.config import Config


class GraphServiceError(Exception):
    """图谱服务异常（连接失败、查询失败等）。"""

    def __init__(self, message: str):
        super().__init__("图谱服务不可用，请确认 Neo4j 已启动")
        self.detail = message


class GraphService:
    """懒加载单例式 Neo4j 查询封装。"""

    _driver = None

    @classmethod
    def _get_driver(cls):
        if cls._driver is None:
            try:
                cls._driver = GraphDatabase.driver(
                    Config.NEO4J_URI,
                    auth=(Config.NEO4J_USER, Config.NEO4J_PASSWORD),
                )
                cls._driver.verify_connectivity()
            except Neo4jError as exc:
                raise GraphServiceError(str(exc)) from exc
        return cls._driver

    @classmethod
    def close(cls):
        if cls._driver is not None:
            cls._driver.close()
            cls._driver = None

    @staticmethod
    def _node_to_dict(node) -> dict:
        data = dict(node)
        data.setdefault("aliases", [])
        return {"id": data.get("id"), "type": data.get("type"),
                "name_zh": data.get("name_zh"), "name_en": data.get("name_en"),
                "desc": data.get("desc"), "source_name": data.get("source_name"),
                "source_url": data.get("source_url")}

    @classmethod
    def overview(cls) -> dict:
        """图谱概览：实体总数、关系总数与分类统计。"""
        query = (
            "MATCH (n:Entity) WITH n.type AS type, count(n) AS c "
            "RETURN type, c ORDER BY type"
        )
        with cls._get_driver().session() as session:
            type_counts = {r["type"]: r["c"] for r in session.run(query)}
            total_nodes = session.run("MATCH (n:Entity) RETURN count(n) AS c").single()["c"]
            total_rels = session.run(
                "MATCH ()-[r:RELATES]->() RETURN count(r) AS c").single()["c"]
            rel_counts = {r["type"]: r["c"] for r in session.run(
                "MATCH ()-[r:RELATES]->() RETURN r.type AS type, count(r) AS c")}
        return {
            "totalNodes": total_nodes,
            "totalRelations": total_rels,
            "nodeCountsByType": type_counts,
            "relationCountsByType": rel_counts,
        }

    @classmethod
    def search(cls, keyword: str, entity_type: str | None = None,
               limit: int = 20) -> list[dict]:
        """按关键词搜索实体（匹配中文名、英文名与别名）。"""
        query = (
            "MATCH (n:Entity) "
            "WHERE n.name_zh CONTAINS $kw "
            "   OR toLower(n.name_en) CONTAINS toLower($kw) "
            "   OR any(a IN n.aliases WHERE a CONTAINS $kw) "
            "   $type_check "
            "RETURN n ORDER BY n.type, n.name_zh LIMIT $limit"
        )
        query = query.replace("$type_check",
                              "AND n.type = $type " if entity_type else "")
        params: dict = {"kw": keyword, "limit": limit}
        if entity_type:
            params["type"] = entity_type
        with cls._get_driver().session() as session:
            return [cls._node_to_dict(r["n"]) for r in session.run(query, params)]

    @classmethod
    def node_detail(cls, node_id: str) -> dict | None:
        """获取实体详情。"""
        with cls._get_driver().session() as session:
            record = session.run(
                "MATCH (n:Entity {id: $id}) RETURN n", id=node_id).single()
            return cls._node_to_dict(record["n"]) if record else None

    @classmethod
    def neighbors(cls, node_id: str, limit: int = 50) -> dict | None:
        """查询实体的直接邻居与关系（不限方向）。"""
        query = (
            "MATCH (a:Entity {id: $id})-[r:RELATES]-(b:Entity) "
            "RETURN a AS source, type(r) AS rel_label, r.type AS rel_type, "
            "       startNode(r) = a AS outgoing, b AS target "
            "LIMIT $limit"
        )
        with cls._get_driver().session() as session:
            records = list(session.run(query, id=node_id, limit=limit))
        if not records:
            return None
        result = {
            "source": cls._node_to_dict(records[0]["source"]),
            "neighbors": [
                {
                    "node": cls._node_to_dict(r["target"]),
                    "relType": r["rel_type"],
                    "direction": "outgoing" if r["outgoing"] else "incoming",
                }
                for r in records
            ],
        }
        return result

    @classmethod
    def path(cls, source_id: str, target_id: str, max_hops: int = 4) -> dict | None:
        """查询两个实体之间的最短关联路径（P1）。"""
        query = (
            "MATCH (a:Entity {id: $src}), (b:Entity {id: $dst}), "
            "p = shortestPath((a)-[:RELATES*1..%d]-(b)) "
            "RETURN p" % max_hops
        )
        try:
            with cls._get_driver().session() as session:
                record = session.run(query, src=source_id, dst=target_id).single()
        except Neo4jError as exc:
            raise GraphServiceError(str(exc)) from exc
        if record is None:
            return None
        p = record["p"]
        nodes = [cls._node_to_dict(n) for n in p.nodes]
        rels = [{"relType": r["type"], "source": r.start_node["id"],
                 "target": r.end_node["id"]} for r in p.relationships]
        return {"length": len(p.relationships), "nodes": nodes, "relations": rels}


def get_graph_service() -> GraphService:
    return GraphService
