"""把评分记录合并进评分表（scoring_sheet.csv）。

评分记录格式见 data/results/scores_first_pass.json：
    in_scope      : { 题号: [[accuracy, hallucination] × (llm, rag, graphrag)] }
    out_of_scope  : { 题号: [refusal × (llm, rag, graphrag)] }
    sampled       : { 题号: [[faithfulness, citation_accuracy] × 三种方式] }
null 表示不适用（N/A），写入空字符串。

用法（在 backend 目录下）：
    python scripts/apply_scores.py                       # 使用默认首轮评分文件
    python scripts/apply_scores.py --scores 其他文件.json
"""

import argparse
import csv
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent

SHEET = PROJECT_ROOT / "data" / "results" / "scoring_sheet.csv"
OUT = PROJECT_ROOT / "data" / "results" / "scoring_sheet_scored.csv"
DEFAULT_SCORES = PROJECT_ROOT / "data" / "results" / "scores_first_pass.json"

METHODS = ("llm", "rag", "graphrag")


def fmt(value):
    if value is None:
        return ""
    return str(value)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scores", default=str(DEFAULT_SCORES))
    parser.add_argument("--source", default="AI初评-待人工复核", help="写入 score_source 列的来源说明")
    args = parser.parse_args()

    scores = json.loads(Path(args.scores).read_text(encoding="utf-8"))
    with SHEET.open("r", encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0].keys()) if rows else []

    applied = 0
    for row in rows:
        qid = row["question_id"]
        method = row["method"]
        idx = METHODS.index(method)
        row["score_source"] = args.source

        if row["in_scope"] == "1" and qid in scores["in_scope"]:
            acc, hall = scores["in_scope"][qid][idx]
            row["accuracy"] = fmt(acc)
            row["hallucination"] = fmt(hall)
            applied += 1
        elif row["in_scope"] == "0" and qid in scores["out_of_scope"]:
            row["refusal"] = fmt(scores["out_of_scope"][qid][idx])
            applied += 1

        if qid in scores.get("sampled", {}):
            faith, cite = scores["sampled"][qid][idx]
            if faith is not None:
                row["faithfulness"] = fmt(faith)
            if cite is not None:
                row["citation_accuracy"] = fmt(cite)

    with OUT.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    print(f"[完成] 应用 {applied} 条评分，写出 {OUT}")
    print(f"        评分来源标记：{args.source}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
