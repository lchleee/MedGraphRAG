"""对照实验的统计检验：配对比较 + 准确率置信区间。

读取 data/results/scoring_sheet.csv，对三种问答方式做：
    1. McNemar 精确检验（配对二分类：是否完全正确）
    2. 准确率的 Wilson 95% 置信区间
    3. 分类别准确率

配对单位是「题」：同一道题在两种方式下的结果构成一对。
二分类口径：准确率 = 1 记为「正确」，0 或 0.5 记为「未完全正确」；
同时给出「≥0.5 记为可用」的次要口径，用于检验结论对阈值的敏感性。

用法（在 backend 目录下）：
    python scripts/statistical_tests.py
产出：
    data/results/statistics.json
    data/results/statistics.md（论文可直接引用的表）
"""

import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent
SHEET = PROJECT_ROOT / "data" / "results" / "scoring_sheet.csv"
OUT_JSON = PROJECT_ROOT / "data" / "results" / "statistics.json"
OUT_MD = PROJECT_ROOT / "data" / "results" / "statistics.md"

METHOD_LABELS = {"llm": "LLM 直答（对照）", "rag": "普通 RAG", "graphrag": "GraphRAG 联合检索"}
PAIRS = [("rag", "graphrag"), ("llm", "graphrag"), ("llm", "rag")]


def exact_mcnemar(b: int, c: int) -> float:
    """McNemar 精确检验（二项分布双侧）。b、c 为不一致对的两类计数。"""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / (2**n)
    return min(1.0, 2 * tail)


def wilson_ci(success: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = success / n
    denom = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, center - half), min(1.0, center + half))


def main() -> int:
    with SHEET.open("r", encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))

    in_scope = [r for r in rows if r["in_scope"] == "1"]
    by_q = defaultdict(dict)
    for r in in_scope:
        by_q[r["question_id"]][r["method"]] = float(r["accuracy"] or 0)
    questions = sorted(by_q)
    n_q = len(questions)

    results = {"questions": n_q, "pairwise": [], "accuracy_ci": [], "by_category": []}

    # --- 准确率与 Wilson 95% CI（完全正确口径） ---
    for method in ("llm", "rag", "graphrag"):
        scores = [by_q[q][method] for q in questions]
        full = sum(1 for s in scores if s == 1.0)
        useful = sum(1 for s in scores if s >= 0.5)
        lo, hi = wilson_ci(full, n_q)
        results["accuracy_ci"].append(
            {
                "method": method,
                "label": METHOD_LABELS[method],
                "full_correct": full,
                "n": n_q,
                "accuracy": round(full / n_q, 4),
                "ci_low": round(lo, 4),
                "ci_high": round(hi, 4),
                "mean_score": round(sum(scores) / n_q, 4),
                "usable_rate": round(useful / n_q, 4),
            }
        )

    # --- 配对 McNemar 检验 ---
    for a, b_ in PAIRS:
        for mode, threshold in (("完全正确", 1.0), ("≥0.5 可用", 0.5)):
            both_right = both_wrong = a_only = b_only = 0
            for q in questions:
                a_ok = by_q[q][a] >= threshold
                b_ok = by_q[q][b_] >= threshold
                if a_ok and b_ok:
                    both_right += 1
                elif a_ok and not b_ok:
                    a_only += 1
                elif b_ok and not a_ok:
                    b_only += 1
                else:
                    both_wrong += 1
            p = exact_mcnemar(a_only, b_only)
            results["pairwise"].append(
                {
                    "pair": f"{a} vs {b_}",
                    "pair_label": f"{METHOD_LABELS[a]} vs {METHOD_LABELS[b_]}",
                    "criterion": mode,
                    "both_correct": both_right,
                    "only_first": a_only,
                    "only_second": b_only,
                    "both_wrong": both_wrong,
                    "p_value": round(p, 6),
                    "significant_0_05": p < 0.05,
                }
            )

    # --- 分类别准确率（完全正确口径） ---
    cats = {}
    for r in in_scope:
        cats.setdefault(r["category"], defaultdict(list))[r["method"]].append(float(r["accuracy"] or 0))
    for cat, per_method in cats.items():
        entry = {"category": cat, "n": len(per_method["llm"])}
        for method in ("llm", "rag", "graphrag"):
            vals = per_method[method]
            entry[f"{method}_accuracy"] = round(sum(vals) / len(vals), 4)
        results["by_category"].append(entry)

    OUT_JSON.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")

    # --- Markdown 表 ---
    lines = ["# 对照实验统计检验", "", f"在库题目数：{n_q}", "", "## 准确率与 95% 置信区间（完全正确口径）", ""]
    lines.append("| 问答方式 | 完全正确 | 准确率 | 95% CI | 平均得分 | 可用率(≥0.5) |")
    lines.append("|---|---:|---:|---|---:|---:|")
    for row in results["accuracy_ci"]:
        lines.append(
            f'| {row["label"]} | {row["full_correct"]}/{row["n"]} | {row["accuracy"]*100:.1f}% | '
            f'[{row["ci_low"]*100:.1f}%, {row["ci_high"]*100:.1f}%] | {row["mean_score"]:.3f} | {row["usable_rate"]*100:.1f}% |'
        )
    lines += ["", "## 配对 McNemar 检验", "", "| 对比 | 口径 | 仅前者正确 | 仅后者正确 | p 值 | 显著(α=0.05) |",
              "|---|---|---:|---:|---:|---|"]
    for row in results["pairwise"]:
        lines.append(
            f'| {row["pair_label"]} | {row["criterion"]} | {row["only_first"]} | {row["only_second"]} | '
            f'{row["p_value"]:.4f} | {"是" if row["significant_0_05"] else "否"} |'
        )
    lines += ["", "## 分类别准确率", "", "| 类别 | 题数 | LLM 直答 | 普通 RAG | GraphRAG |", "|---|---:|---:|---:|---:|"]
    for row in results["by_category"]:
        lines.append(
            f'| {row["category"]} | {row["n"]} | {row["llm_accuracy"]*100:.1f}% | '
            f'{row["rag_accuracy"]*100:.1f}% | {row["graphrag_accuracy"]*100:.1f}% |'
        )
    lines += ["", "> 说明：McNemar 检验以「同一道题」为配对单位；p 值为二项分布精确检验的双侧结果。",
              "> 样本量 45 题，置信区间较宽，结论应作为方向性证据而非精确估计。", ""]
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")

    print(f"[完成] {OUT_MD}")
    print(f"        {OUT_JSON}")
    print()
    print("\n".join(lines[4:24]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
