"""依据原始输出生成人工评分表（自动预填要点命中、引用有效性、可疑断言）。

产出 data/results/scoring_sheet.csv：
    - 自动预填列：key_points_total / key_points_hit / missing_points / cited / citation_out_of_range /
                  citation_valid / numbers / unsupported_entities / suggested_accuracy
    - 待人工填写列：accuracy / hallucination / faithfulness / citation_accuracy / notes

评分口径见 data/test/evaluation_rules.md。

用法（在 backend 目录下）：
    python scripts/build_scoring_sheet.py
"""

import csv
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR / "scripts"))

from eval_utils import (  # noqa: E402
    build_kb_names,
    evidence_citation_check,
    hit_key_points,
    load_json,
    load_jsonl,
    numeric_claims,
    unsupported_entities,
)

RAW = PROJECT_ROOT / "data" / "results" / "raw_outputs.jsonl"
TEST_SET = PROJECT_ROOT / "data" / "test" / "test_set.json"
ENTITIES = PROJECT_ROOT / "data" / "imported" / "entities.json"
OUT_CSV = PROJECT_ROOT / "data" / "results" / "scoring_sheet.csv"

SAMPLED_QUESTION_IDS = {"Q05", "Q10", "Q15", "Q20", "Q25", "Q30", "Q35", "Q40", "Q45", "Q50"}

FIELDS = [
    "question_id", "category", "in_scope", "sampled", "method", "question",
    "key_points_total", "key_points_hit", "hit_points", "missing_points",
    "evidence_count", "cited", "citation_out_of_range", "citation_valid",
    "numbers", "unsupported_entities", "suggested_accuracy", "insufficient_evidence",
    "accuracy", "refusal", "hallucination", "faithfulness", "citation_accuracy", "notes", "score_source",
]


def main() -> int:
    if not RAW.exists():
        print(f"[失败] 找不到原始输出：{RAW}，请先运行 run_evaluation.py")
        return 1
    questions = {q["id"]: q for q in load_json(TEST_SET)["questions"]}
    kb_names = build_kb_names(ENTITIES)
    rows = load_jsonl(RAW)

    out_rows = []
    for rec in rows:
        q = questions[rec["question_id"]]
        hit, miss = hit_key_points(q, rec.get("answer", ""))
        total = len(q.get("key_points", []))
        cited, out_of_range, citation_valid = evidence_citation_check(rec.get("answer", ""), rec.get("evidence", []))
        ratio = (len(hit) / total) if total else None
        suggested = ""
        if q.get("in_scope") and ratio is not None:
            suggested = "1" if ratio >= 0.8 else ("0.5" if ratio >= 0.4 else "0")
        out_rows.append(
            {
                "question_id": rec["question_id"],
                "category": rec["category"],
                "in_scope": "1" if rec.get("in_scope", True) else "0",
                "sampled": "1" if rec["question_id"] in SAMPLED_QUESTION_IDS else "0",
                "method": rec["method"],
                "question": rec["question"],
                "key_points_total": total,
                "key_points_hit": len(hit),
                "hit_points": "；".join(hit),
                "missing_points": "；".join(miss),
                "evidence_count": len(rec.get("evidence", [])),
                "cited": "、".join(str(n) for n in cited),
                "citation_out_of_range": "、".join(str(n) for n in out_of_range),
                "citation_valid": "" if not cited else ("1" if citation_valid else "0"),
                "numbers": "、".join(dict.fromkeys(numeric_claims(rec.get("answer", "")))),
                "unsupported_entities": "；".join(
                    unsupported_entities(rec.get("answer", ""), rec.get("evidence", []), q, kb_names)
                ),
                "suggested_accuracy": suggested,
                "insufficient_evidence": "1" if rec.get("insufficient_evidence") else "0",
                "accuracy": "", "refusal": "", "hallucination": "", "faithfulness": "", "citation_accuracy": "",
                "notes": "", "score_source": "",
            }
        )

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(out_rows)

    low = [r for r in out_rows if r["in_scope"] == "1" and r["suggested_accuracy"] == "0"]
    print(f"[完成] 生成评分表 {len(out_rows)} 行：{OUT_CSV}")
    print(f"        自动判定准确率 0 分的行：{len(low)}（需重点人工复核）")
    print("        下一步：逐行填写 accuracy / hallucination（及抽样行的 faithfulness / citation_accuracy）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
