"""消融实验：隔离 GraphRAG 各组成部分的贡献。

三个消融条件（其余配置与主实验完全一致）：

    graphrag_no_graph   GraphRAG 去掉图谱结构化事实：保留实体识别与文本检索，
                        但不把图谱邻居写入提示词 —— 隔离「图谱关系」的贡献
    rag_alias           RAG + 别名扩展：检索前用别名词典把问题中的别名扩展为标准名
                        —— 隔离「实体链接」对纯文本检索的贡献
    graphrag_no_intent  GraphRAG 去掉意图过滤：不按问题意图筛选邻居关系类型
                        —— 隔离「意图分析」的贡献

只跑知识库范围内的 45 题（超范围题不评价准确率）。

用法（在 backend 目录下）：
    python scripts/run_ablation.py
    python scripts/run_ablation.py --limit 3   # 快速验证链路

产出：
    data/results/ablation_outputs.jsonl
    data/results/ablation_manifest.json
"""

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.config import Config  # noqa: E402
from app.services import qa_service  # noqa: E402

TEST_SET = PROJECT_ROOT / "data" / "test" / "test_set.json"
RESULTS_DIR = PROJECT_ROOT / "data" / "results"
RAW_OUTPUT = RESULTS_DIR / "ablation_outputs.jsonl"
MANIFEST = RESULTS_DIR / "ablation_manifest.json"

CONDITIONS = [
    {
        "id": "rag",
        "label": "普通 RAG（基线）",
        "method": "rag",
        "flags": {},
    },
    {
        "id": "graphrag",
        "label": "完整 GraphRAG（基线）",
        "method": "graphrag",
        "flags": {},
    },
    {
        "id": "graphrag_no_graph",
        "label": "GraphRAG 去图谱事实",
        "method": "graphrag",
        "flags": {"use_graph_facts": False},
    },
    {
        "id": "rag_alias",
        "label": "RAG + 别名扩展",
        "method": "rag",
        "flags": {"expand_query": True},
    },
    {
        "id": "graphrag_no_intent",
        "label": "GraphRAG 去意图过滤",
        "method": "graphrag",
        "flags": {"filter_intent": False},
    },
]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0, help="只跑前 N 题（0 表示全部）")
    args = parser.parse_args()

    payload = json.loads(TEST_SET.read_text(encoding="utf-8"))
    questions = [q for q in payload["questions"] if q.get("in_scope", True)]
    if args.limit:
        questions = questions[: args.limit]

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    RAW_OUTPUT.write_text("", encoding="utf-8")

    started = datetime.now().isoformat(timespec="seconds")
    print(f"[开始] {len(questions)} 题 × {len(CONDITIONS)} 个消融条件 = {len(questions) * len(CONDITIONS)} 次调用")

    total = failed = 0
    t0 = time.perf_counter()

    with RAW_OUTPUT.open("a", encoding="utf-8") as fh:
        for index, item in enumerate(questions, 1):
            for cond in CONDITIONS:
                record = {
                    "question_id": item["id"],
                    "category": item["category"],
                    "question": item["question"],
                    "condition": cond["id"],
                    "condition_label": cond["label"],
                    "base_method": cond["method"],
                    "flags": cond["flags"],
                    "model": Config.GLM_MODEL,
                    "temperature": 0.2,
                    "run_at": datetime.now().isoformat(timespec="seconds"),
                }
                t1 = time.perf_counter()
                try:
                    # 与主实验同一引用口径（v1），只改变消融条件本身
                    result = qa_service.ask(
                        item["question"], cond["method"], cite_graph_facts=False, **cond["flags"]
                    )
                    record.update(
                        {
                            "ok": True,
                            "answer": result["answer"],
                            "evidence": result.get("evidence", []),
                            "sources": result.get("sources", []),
                            "matched_entities": result.get("matchedEntities", []),
                            "insufficient_evidence": result.get("insufficientEvidence", False),
                            "graph_fact_count": sum(1 for e in result.get("evidence", []) if e.get("type") == "graph"),
                            "text_evidence_count": sum(1 for e in result.get("evidence", []) if e.get("type") == "text"),
                        }
                    )
                except qa_service.QAError as exc:
                    failed += 1
                    record.update({"ok": False, "error": str(exc), "answer": ""})
                record["latency_ms"] = int((time.perf_counter() - t1) * 1000)
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
                fh.flush()
                total += 1
                print(
                    f'  [{index:02d}/{len(questions)}] {item["id"]} {cond["id"]:<20} '
                    f'{"OK " if record["ok"] else "ERR"} {record["latency_ms"]:>6d}ms '
                    f'facts={record.get("graph_fact_count", 0):>2d} text={record.get("text_evidence_count", 0)}'
                )

    elapsed = time.perf_counter() - t0
    manifest = {
        "started_at": started,
        "finished_at": datetime.now().isoformat(timespec="seconds"),
        "elapsed_seconds": round(elapsed, 1),
        "test_set_version": payload["meta"]["version"],
        "question_count": len(questions),
        "conditions": [{"id": c["id"], "label": c["label"], "method": c["method"], "flags": c["flags"]} for c in CONDITIONS],
        "calls": total,
        "failed_calls": failed,
        "model": Config.GLM_MODEL,
        "temperature": 0.2,
        "retrieval": {
            "rag_top_k": qa_service.RAG_TOP_K,
            "graph_top_k": qa_service.GRAPH_TOP_K,
            "score_threshold": qa_service.SCORE_THRESHOLD,
            "max_expand_terms": qa_service.MAX_EXPAND_TERMS,
        },
    }
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\n[完成] {total} 次调用，失败 {failed} 次，耗时 {elapsed / 60:.1f} 分钟")
    print(f"原始输出：{RAW_OUTPUT}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
