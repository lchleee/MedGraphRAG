"""把人工复核结果从 Excel 复核表导入评分表。

读取 data/results/review_sheet.xlsx 中人工填写的列：
    全量评价  → 我的准确率（E）、我的幻觉（F）
    拒答评价  → 我的判定（E）
    抽样评价  → 我的忠实度（G）、我的引用准确率（H）

写回 data/results/scoring_sheet.csv（score_source = 人工复核），
随后运行 aggregate_metrics.py 即可更新指标与前端页面。

用法（在 backend 目录下）：
    python scripts/import_review.py
    python scripts/import_review.py --source "人工复核（作者）"
"""

import argparse
import csv
import sys
from pathlib import Path

from openpyxl import load_workbook

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent

REVIEW = PROJECT_ROOT / "data" / "results" / "review_sheet.xlsx"
SHEET = PROJECT_ROOT / "data" / "results" / "scoring_sheet.csv"

METHOD_MAP = {"LLM 直答（对照）": "llm", "普通 RAG": "rag", "GraphRAG 联合检索": "graphrag"}

COL_QID = 1
COL_METHOD = 2
COL_ACCURACY = 5
COL_HALLUCINATION = 6
COL_REFUSAL = 5
COL_FAITHFULNESS = 7
COL_CITATION = 8
FIRST_DATA_ROW = 3  # 第 1 行表头，第 2 行操作提示


def cell_value(ws, row: int, col: int):
    value = ws.cell(row=row, column=col).value
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    return value


def num_str(value: float) -> str:
    """整数分数写成 1 而不是 1.0，保持评分表可读。"""
    number = float(value)
    return str(int(number)) if number.is_integer() else str(number)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default="人工复核", help="写入 score_source 列的来源说明")
    parser.add_argument("--review", default=str(REVIEW), help="复核表路径")
    parser.add_argument("--sheet", default=str(SHEET), help="输出的评分表路径")
    args = parser.parse_args()

    review_path = Path(args.review)
    sheet_path = Path(args.sheet)
    if not review_path.exists():
        print(f"[失败] 找不到复核表：{review_path}")
        print("       请先运行 python scripts/build_review_xlsx.py 生成")
        return 1

    wb = load_workbook(review_path, data_only=True)
    accuracy, hallucination, refusal, faithfulness, citation = {}, {}, {}, {}, {}
    missing = []

    ws = wb["全量评价"]
    for r in range(FIRST_DATA_ROW, ws.max_row + 1):
        qid = cell_value(ws, r, COL_QID)
        if not qid:
            continue
        method = METHOD_MAP.get(cell_value(ws, r, COL_METHOD))
        acc = cell_value(ws, r, COL_ACCURACY)
        hall = cell_value(ws, r, COL_HALLUCINATION)
        if acc is None or hall is None:
            missing.append(f"{qid}/{method} 缺准确率或幻觉判定")
            continue
        accuracy[(qid, method)] = float(acc)
        hallucination[(qid, method)] = float(hall)

    ws = wb["拒答评价"]
    for r in range(FIRST_DATA_ROW, ws.max_row + 1):
        qid = cell_value(ws, r, COL_QID)
        if not qid:
            continue
        method = METHOD_MAP.get(cell_value(ws, r, COL_METHOD))
        val = cell_value(ws, r, COL_REFUSAL)
        if val is None:
            missing.append(f"{qid}/{method} 缺拒答判定")
            continue
        refusal[(qid, method)] = float(val)

    ws = wb["抽样评价"]
    for r in range(FIRST_DATA_ROW, ws.max_row + 1):
        qid = cell_value(ws, r, COL_QID)
        if not qid:
            continue
        method = METHOD_MAP.get(cell_value(ws, r, COL_METHOD))
        faith = cell_value(ws, r, COL_FAITHFULNESS)
        cite = cell_value(ws, r, COL_CITATION)
        if faith is not None:
            faithfulness[(qid, method)] = float(faith)
        if cite is not None:
            citation[(qid, method)] = float(cite)

    if missing:
        print(f"[失败] 复核表还有 {len(missing)} 处未填写，例如：")
        for item in missing[:10]:
            print("   ", item)
        print("       请填写完成后再导入（抽样评价中的 N/A 行可留空）")
        return 1

    with SHEET.open("r", encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0].keys()) if rows else []

    for row in rows:
        key = (row["question_id"], row["method"])
        if row["in_scope"] == "1":
            row["accuracy"] = num_str(accuracy[key])
            row["hallucination"] = num_str(hallucination[key])
        else:
            row["refusal"] = num_str(refusal[key])
        if key in faithfulness:
            row["faithfulness"] = num_str(faithfulness[key])
        if key in citation:
            row["citation_accuracy"] = num_str(citation[key])
        row["score_source"] = args.source

    with sheet_path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    print(f"[完成] 已把复核结果写入 {sheet_path}")
    print(f"        准确率 {len(accuracy)} 条 / 拒答 {len(refusal)} 条 / 忠实度 {len(faithfulness)} 条 / 引用 {len(citation)} 条")
    print(f"        评分来源：{args.source}")
    print("        下一步：python scripts/aggregate_metrics.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
