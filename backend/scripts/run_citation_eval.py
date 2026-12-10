"""引用可追溯性实验（v2）：给图谱事实编号并要求模型逐句标注。

与主实验（v1）的唯一区别：提示词中图谱事实带「图谱k」编号，并要求模型在正文里
逐句标注引用编号；其余配置（模型、temperature、检索参数、阈值）完全相同。

产出：
    data/results/citation_outputs.jsonl    45 题原始输出（含句子级对齐）
    data/results/citation_eval.md/json     汇总指标

用法（在 backend 目录下）：
    python scripts/run_citation_eval.py
    python scripts/run_citation_eval.py --limit 3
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
sys.path.insert(0, str(BACKEND_DIR / "scripts"))

from app.config import Config  # noqa: E402
from app.services import qa_service  # noqa: E402
from eval_utils import hit_key_points, load_json  # noqa: E402

TEST_SET = PROJECT_ROOT / "data" / "test" / "test_set.json"
RESULTS = PROJECT_ROOT / "data" / "results"
RAW = RESULTS / "citation_outputs.jsonl"
OUT_MD = RESULTS / "citation_eval.md"
OUT_JSON = RESULTS / "citation_eval.json"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    payload = json.loads(TEST_SET.read_text(encoding="utf-8"))
    questions = [q for q in payload["questions"] if q.get("in_scope", True)]
    if args.limit:
        questions = questions[: args.limit]

    RESULTS.mkdir(parents=True, exist_ok=True)
    RAW.write_text("", encoding="utf-8")
    started = datetime.now().isoformat(timespec="seconds")
    print(f"[开始] {len(questions)} 题 · GraphRAG v2（图谱事实编号 + 逐句标注）")

    records = []
    t0 = time.perf_counter()
    with RAW.open("a", encoding="utf-8") as fh:
        for index, item in enumerate(questions, 1):
            try:
                result = qa_service.ask(item["question"], "graphrag", cite_graph_facts=True)
                record = {
                    "question_id": item["id"],
                    "category": item["category"],
                    "question": item["question"],
                    "method": "graphrag",
                    "citation_scheme": result.get("citationScheme"),
                    "answer": result["answer"],
                    "evidence": result["evidence"],
                    "sentences": result["sentences"],
                    "support_rate": result.get("evidenceSupportRate"),
                    "coverage_rate": result.get("evidenceCoverageRate"),
                    "insufficient_evidence": result.get("insufficientEvidence"),
                    "ok": True,
                }
                hit, miss = hit_key_points(item, result["answer"])
                record["key_points_hit"] = len(hit)
                record["key_points_total"] = len(item.get("key_points", []))
                record["missing_points"] = miss
                ratio = len(hit) / len(item["key_points"]) if item["key_points"] else 0
                record["suggested_accuracy"] = 1 if ratio >= 0.8 else (0.5 if ratio >= 0.4 else 0)
            except qa_service.QAError as exc:
                record = {"question_id": item["id"], "ok": False, "error": str(exc)}
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
            fh.flush()
            records.append(record)
            if record.get("ok"):
                print(
                    f'  [{index:02d}/{len(questions)}] {item["id"]} 要点 {record["key_points_hit"]}/'
                    f'{record["key_points_total"]} 支持率 {record["support_rate"]:.2f} '
                    f'覆盖 {record["coverage_rate"]:.2f}'
                )

    elapsed = time.perf_counter() - t0
    ok_records = [r for r in records if r.get("ok")]

    # 汇总
    total_sentences = sum(len(r["sentences"]) for r in ok_records)
    explicit = sum(1 for r in ok_records for s in r["sentences"] if s["status"] == "explicit")
    inferred = sum(1 for r in ok_records for s in r["sentences"] if s["status"] == "inferred")
    partial = sum(1 for r in ok_records for s in r["sentences"] if s["status"] == "partial")
    none = sum(1 for r in ok_records for s in r["sentences"] if s["status"] == "none")
    cited_ids = sum(len(s["evidence_ids"]) for r in ok_records for s in r["sentences"] if s["status"] == "explicit")
    invalid_ids = sum(len(s["invalid_ids"]) for r in ok_records for s in r["sentences"])
    mean_accuracy = sum(r["suggested_accuracy"] for r in ok_records) / len(ok_records) if ok_records else 0
    full = sum(1 for r in ok_records if r["suggested_accuracy"] == 1)

    summary = {
        "finished_at": datetime.now().isoformat(timespec="seconds"),
        "started_at": started,
        "elapsed_seconds": round(elapsed, 1),
        "model": Config.GLM_MODEL,
        "question_count": len(questions),
        "ok_count": len(ok_records),
        "mean_accuracy": round(mean_accuracy, 4),
        "full_correct": full,
        "sentences": {
            "total": total_sentences,
            "explicit": explicit,
            "inferred": inferred,
            "partial": partial,
            "none": none,
        },
        "citations": {"declared_ids": cited_ids + invalid_ids, "invalid_ids": invalid_ids},
        "support_rate": round((explicit + inferred) / total_sentences, 4) if total_sentences else 0,
        "coverage_rate": round((explicit + inferred + partial) / total_sentences, 4) if total_sentences else 0,
    }
    OUT_JSON.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    validity = (
        (cited_ids + invalid_ids - invalid_ids) / (cited_ids + invalid_ids) * 100
        if (cited_ids + invalid_ids)
        else 0
    )
    lines = [
        "# 引用可追溯性实验（v2）",
        "",
        f"- 题目：知识库范围内 {len(ok_records)} 题（GraphRAG）",
        f"- 模型：{Config.GLM_MODEL}，temperature=0.2，检索参数与主实验一致",
        "- 与主实验的唯一差异：图谱事实带 `图谱k` 编号，要求模型逐句标注引用",
        "",
        "## 结果",
        "",
        "| 指标 | 数值 |",
        "|---|---:|",
        f'| 回答准确率（平均得分） | {mean_accuracy:.3f}（满分 {full}/{len(ok_records)}） |',
        f'| 句子总数 | {total_sentences} |',
        f'| 模型逐句标注（explicit） | {explicit}（{explicit / total_sentences * 100:.1f}%） |',
        f'| 字面高重合（inferred） | {inferred}（{inferred / total_sentences * 100:.1f}%） |',
        f'| 部分重合（partial） | {partial}（{partial / total_sentences * 100:.1f}%） |',
        f'| 无依据（none） | {none}（{none / total_sentences * 100:.1f}%） |',
        f'| 模型自报引用编号数 | {cited_ids + invalid_ids} |',
        f'| 其中编号无效 | {invalid_ids} |',
        f'| **引用编号有效率** | **{validity:.1f}%** |',
        "",
        "> 句子级别的判定顺序：模型内联标注优先（explicit），无标注时用字符三元组重合度兜底",
        "> （inferred ≥ 0.34，partial 0.20–0.34，其余为 none）。引用编号有效率只统计模型自报的编号。",
        "",
    ]
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print()
    print("\n".join(lines[8:]))
    print(f"已写出：{OUT_MD}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
