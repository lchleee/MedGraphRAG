"""将种子数据导入 Neo4j。

读取 data/imported/ 下的 entities.json 与 relations.json，
重建 Entity 节点（标签 :Entity，含 type 属性）与 RELATES 关系（含 type 属性）。

前置条件：
    1. Neo4j 已启动（默认 bolt://localhost:7687）；
    2. .env 中已配置 NEO4J_PASSWORD。

用法（在 backend 目录下）：
    python scripts/import_to_neo4j.py
"""

import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from neo4j import GraphDatabase  # noqa: E402

from app.config import Config  # noqa: E402

IMPORT_DIR = BACKEND_DIR.parent / "data" / "imported"


def main() -> int:
    if not Config.NEO4J_PASSWORD:
        print("[失败] 未配置 NEO4J_PASSWORD，请先在 .env 中填写 Neo4j 密码")
        return 1

    entities = json.loads((IMPORT_DIR / "entities.json").read_text(encoding="utf-8"))
    relations = json.loads((IMPORT_DIR / "relations.json").read_text(encoding="utf-8"))

    driver = GraphDatabase.driver(
        Config.NEO4J_URI, auth=(Config.NEO4J_USER, Config.NEO4J_PASSWORD)
    )
    try:
        driver.verify_connectivity()
    except Exception as exc:  # noqa: BLE001
        print(f"[失败] 无法连接 Neo4j（{Config.NEO4J_URI}）：{exc}")
        print("       请确认 Neo4j 已启动，并检查 .env 中的连接配置")
        return 1

    with driver.session() as session:
        session.run(
            "CREATE CONSTRAINT entity_id IF NOT EXISTS "
            "FOR (e:Entity) REQUIRE e.id IS UNIQUE"
        )
        # 重建式导入：避免重复运行时产生脏数据
        session.run("MATCH (n:Entity) DETACH DELETE n")

        session.run(
            "UNWIND $rows AS r CREATE (n:Entity) SET n = r",
            rows=entities,
        )
        session.run(
            """
            UNWIND $rows AS r
            MATCH (a:Entity {id: r.source_id})
            MATCH (b:Entity {id: r.target_id})
            CREATE (a)-[rel:RELATES {rel_id: r.id, type: r.type,
                                     source_name: r.source_name}]->(b)
            """,
            rows=relations,
        )

        node_count = session.run("MATCH (n:Entity) RETURN count(n) AS c").single()["c"]
        rel_count = session.run("MATCH ()-[r:RELATES]->() RETURN count(r) AS c").single()["c"]

    driver.close()

    print("=== Neo4j 导入完成 ===")
    print(f"节点：{node_count}（期望 {len(entities)}）")
    print(f"关系：{rel_count}（期望 {len(relations)}）")
    if node_count != len(entities) or rel_count != len(relations):
        print("[失败] 导入数量与期望不一致")
        return 1
    print("[成功] 可访问 http://localhost:7474 用 Cypher 查询验证")
    return 0


if __name__ == "__main__":
    sys.exit(main())
