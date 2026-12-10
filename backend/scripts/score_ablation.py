"""为消融实验生成评分表（自动预填要点命中与可疑数值）。

读取 data/results/ablation_outputs.jsonl，按主实验同一套规则（关键要点覆盖率 +
冲突性错误）预填建议分数，输出 data/results/ablation_sheet.csv 供人工核对。

用法（在 backend 目录下）：
    python scripts/score_ablation.py
"""

import csv
import json
import re
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR / "scripts"))

from eval_utils import hit_key_points, load_json, load_jsonl, numeric_claims  # noqa: E402

RAW = PROJECT_ROOT / "data" / "results" / "ablation_outputs.jsonl"
TEST_SET = PROJECT_ROOT / "data" / "test" / "test_set.json"
OUT_CSV = PROJECT_ROOT / "data" / "results" / "ablation_sheet.csv"

REFUSAL_RE = re.compile(r"资料不足|无法回答|未提及|没有(?:提供|检索到)|不足以")

FIELDS = [
    "condition", "condition_label", "question_id", "category", "question",
    "key_points_hit", "key_points_total", "missing_points", "numbers",
    "refusal_flag", "insufficient_evidence", "answer", "suggested_accuracy", "accuracy", "notes",
]


def main() -> int:
    if not RAW.exists():
        print(f"[失败] 找不到消融输出：{RAW}")
        return 1
    questions = {q["id"]: q for q in load_json(TEST_SET)["questions"]}
    rows = load_jsonl(RAW)

    out = []
    for rec in rows:
        q = questions[rec["question_id"]]
        hit, miss = hit_key_points(q, rec.get("answer", ""))
        total = len(q.get("key_points", []))
        ratio = (len(hit) / total) if total else 0
        refusal = bool(REFUSAL_RE.search(rec.get("answer", "")))
        suggested = 1 if ratio >= 0.8 else (0.5 if ratio >= 0.4 else 0)
        # 知识库内有答案却整题拒答，按规则直接记 0
        if refusal and ratio < 0.4:
            suggested = 0
        out.append(
            {
                "condition": rec["condition"],
                "condition_label": rec["condition_label"],
                "question_id": rec["question_id"],
                "category": rec["category"],
                "question": rec["question"],
                "key_points_hit": len(hit),
                "key_points_total": total,
                "missing_points": "；".join(miss),
                "numbers": "、".join(dict.fromkeys(numeric_claims(rec.get("answer", "")))),
                "refusal_flag": "1" if refusal else "0",
                "insufficient_evidence": "1" if rec.get("insufficient_evidence") else "0",
                "answer": rec.get("answer", ""),
                "suggested_accuracy": suggested,
                "accuracy": "",
                "notes": "",
            }
        )

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(out)

    print(f"[完成] 评分表 {len(out)} 行：{OUT_CSV}")
    for cond in dict.fromkeys(r["condition"] for r in out):
        subset = [r for r in out if r["condition"] == cond]
        full = sum(1 for r in subset if r["suggested_accuracy"] == 1)
        half = sum(1 for r in subset if r["suggested_accuracy"] == 0.5)
        zero = sum(1 for r in subset if r["suggested_accuracy"] == 0)
        mean = sum(r["suggested_accuracy"] for r in subset) / len(subset)
        print(f"  {cond:<20} 建议: 1分 {full:>2} / 0.5分 {half:>2} / 0分 {zero:>2} → 平均 {mean:.3f}")
    print("  下一步：核对 ablation_sheet.csv 的 accuracy 列，再运行 aggregate_ablation.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
