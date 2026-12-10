"""批量运行 LLM / RAG / GraphRAG 三种问答方式的对照实验。

读取 data/test/test_set.json，对每道题依次用三种方式调用 qa_service，
把回答、证据、耗时等原始输出写入 data/results/raw_outputs.jsonl（逐行追加，
中断后可保留已完成部分），并写出实验清单 manifest.json。

用法（在 backend 目录下）：
    python scripts/run_evaluation.py                # 全量 50 题 × 3 方式
    python scripts/run_evaluation.py --limit 3      # 前 3 题，快速验证链路
    python scripts/run_evaluation.py --methods rag  # 只跑指定方式
"""

import argparse
import hashlib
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
RAW_OUTPUT = RESULTS_DIR / "raw_outputs.jsonl"
MANIFEST = RESULTS_DIR / "manifest.json"

ALL_METHODS = ("llm", "rag", "graphrag")


def load_questions() -> tuple[dict, list[dict]]:
    payload = json.loads(TEST_SET.read_text(encoding="utf-8"))
    return payload, payload["questions"]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0, help="只跑前 N 题（0 表示全部）")
    parser.add_argument("--methods", default=",".join(ALL_METHODS), help="逗号分隔的问答方式")
    parser.add_argument("--out", default=str(RAW_OUTPUT), help="原始输出文件路径")
    args = parser.parse_args()

    methods = [m.strip() for m in args.methods.split(",") if m.strip()]
    for m in methods:
        if m not in ALL_METHODS:
            print(f"[失败] 不支持的问答方式：{m}")
            return 1

    payload, questions = load_questions()
    if args.limit:
        questions = questions[: args.limit]

    out_path = Path(args.out)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path.write_text("", encoding="utf-8")

    test_set_sha = hashlib.sha256(TEST_SET.read_bytes()).hexdigest()
    started_at = datetime.now().isoformat(timespec="seconds")
    print(f"[开始] {len(questions)} 题 × {len(methods)} 方式 = {len(questions) * len(methods)} 次调用")
    print(f"[模型] {Config.GLM_MODEL}，temperature=0.2，max_tokens=1024")

    total = 0
    failed = 0
    t_start = time.perf_counter()

    with out_path.open("a", encoding="utf-8") as fh:
        for index, item in enumerate(questions, 1):
            for method in methods:
                record = {
                    "question_id": item["id"],
                    "category": item["category"],
                    "in_scope": item.get("in_scope", True),
                    "question": item["question"],
                    "method": method,
                    "model": Config.GLM_MODEL,
                    "temperature": 0.2,
                    "max_tokens": 1024,
                    "run_at": datetime.now().isoformat(timespec="seconds"),
                }
                t0 = time.perf_counter()
                try:
                    # 主实验使用 v1 引用口径（图谱事实不带编号），保证与已发布的实验数据一致
                    result = qa_service.ask(item["question"], method, cite_graph_facts=False)
                    record.update(
                        {
                            "ok": True,
                            "answer": result["answer"],
                            "evidence": result.get("evidence", []),
                            "sources": result.get("sources", []),
                            "matched_entities": result.get("matchedEntities", []),
                            "insufficient_evidence": result.get("insufficientEvidence", False),
                        }
                    )
                except qa_service.QAError as exc:
                    failed += 1
                    record.update({"ok": False, "error": str(exc), "answer": ""})
                record["latency_ms"] = int((time.perf_counter() - t0) * 1000)

                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
                fh.flush()
                total += 1
                print(
                    f"  [{index:02d}/{len(questions)}] {item['id']} {method:<8} "
                    f"{'OK ' if record['ok'] else 'ERR'} {record['latency_ms']:>6d}ms "
                    f"ans={len(record.get('answer', ''))}字 ev={len(record.get('evidence', []))}"
                )

    elapsed = time.perf_counter() - t_start
    try:
        raw_output_ref = str(out_path.resolve().relative_to(PROJECT_ROOT))
    except ValueError:
        raw_output_ref = str(out_path.resolve())
    manifest = {
        "started_at": started_at,
        "finished_at": datetime.now().isoformat(timespec="seconds"),
        "elapsed_seconds": round(elapsed, 1),
        "test_set": str(TEST_SET.relative_to(PROJECT_ROOT)),
        "test_set_sha256": test_set_sha,
        "test_set_version": payload["meta"]["version"],
        "question_count": len(questions),
        "methods": methods,
        "calls": total,
        "failed_calls": failed,
        "model": Config.GLM_MODEL,
        "base_url": Config.GLM_BASE_URL,
        "temperature": 0.2,
        "max_tokens": 1024,
        "retrieval": {"rag_top_k": qa_service.RAG_TOP_K, "graph_top_k": qa_service.GRAPH_TOP_K,
                      "score_threshold": qa_service.SCORE_THRESHOLD},
        "raw_output": raw_output_ref,
    }
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\n[完成] {total} 次调用，失败 {failed} 次，耗时 {elapsed / 60:.1f} 分钟")
    print(f"原始输出：{out_path}")
    print(f"实验清单：{MANIFEST}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
