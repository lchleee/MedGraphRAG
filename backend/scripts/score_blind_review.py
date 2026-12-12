"""计算盲评结果：第二位评分者与规则引擎、模型的一致性与 Cohen's κ。

用法：
    backend/.venv/Scripts/python.exe backend/scripts/score_blind_review.py

读取：
    data/review/blind_review.csv         已填写 rater_level
    data/review/blind_review_key.json    规则等级与模型等级（标准答案）

输出：
    data/results/blind_review_result.json
    data/results/blind_review_result.md
"""

import argparse
import csv
import json
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
REVIEW_DIR = ROOT / "data" / "review"
RESULTS_DIR = ROOT / "data" / "results"

# 各项目等级顺序（用于计算"相邻"与加权 κ）
ORDER = {
    "insomnia": ["低", "中", "较重", "重"],
    "gerd": ["低", "中", "高"],
    "migraine": ["低", "中", "高"],
}
# 统一折叠为三档，便于跨项目计算 κ
COLLAPSE = {"低": "低", "中": "中", "较重": "高", "重": "高", "高": "高"}
LEVEL_KEYS = ["low", "moderate", "high", "very_high"]
SYNONYMS = {
    "低": "低", "轻度": "低", "低风险": "低",
    "中": "中", "中度": "中", "中等": "中", "中风险": "中",
    "较重": "较重", "偏重": "较重", "较重风险": "较重",
    "重": "重", "重度": "重", "高风险": "高", "高": "高",
    "严重": "重",
}


def normalize(raw: str, project: str) -> str | None:
    text = (raw or "").strip()
    if not text:
        return None
    if text in SYNONYMS:
        value = SYNONYMS[text]
        return value if value in ORDER[project] else None
    for key, value in SYNONYMS.items():
        if key and key in text:
            return value if value in ORDER[project] else None
    return None


def kappa(pairs: list[tuple[str, str]]) -> float | None:
    """未加权 Cohen's κ（两评分者，折叠为三档）。"""
    n = len(pairs)
    if n == 0:
        return None
    cats = sorted({a for a, _ in pairs} | {b for _, b in pairs})
    if len(cats) < 2:
        return None
    po = sum(1 for a, b in pairs if a == b) / n
    pe = sum((sum(1 for a, _ in pairs if a == c) / n) * (sum(1 for _, b in pairs if b == c) / n) for c in cats)
    if pe == 1:
        return None
    return round((po - pe) / (1 - pe), 4)


def weighted_kappa(pairs: list[tuple[int, int]], k: int) -> float | None:
    """线性加权 κ，用于有序等级。"""
    n = len(pairs)
    if n == 0 or k < 2:
        return None
    po = 0.0
    for a, b in pairs:
        po += 1 - abs(a - b) / (k - 1)
    po /= n
    pe = 0.0
    for i in range(k):
        pi = sum(1 for a, _ in pairs if a == i) / n
        for j in range(k):
            pj = sum(1 for _, b in pairs if b == j) / n
            pe += (1 - abs(i - j) / (k - 1)) * pi * pj
    if pe == 1:
        return None
    return round((po - pe) / (1 - pe), 4)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rater", default="第二位评分者（非作者）", help="评分者描述，写入结果文件")
    args = parser.parse_args()
    key = json.loads((REVIEW_DIR / "blind_review_key.json").read_text(encoding="utf-8"))
    rows = list(csv.DictReader((REVIEW_DIR / "blind_review.csv").open(encoding="utf-8-sig", newline="")))

    records = []
    for row in rows:
        case_id = row["case_id"].strip()
        if case_id not in key:
            continue
        info = key[case_id]
        project = info["project"]
        rater = normalize(row.get("rater_level", ""), project)
        if rater is None:
            continue
        llm_label = ORDER[project][LEVEL_KEYS.index(info["llm_level"])]
        records.append({
            "case_id": case_id,
            "project": project,
            "rule_level": info["rule_label"],
            "rater_level": rater,
            "llm_level": llm_label,
            "rater_note": (row.get("note") or "").strip(),
        })

    if not records:
        print("[失败] 没有可用的评分：请先在 blind_review.csv 的 rater_level 列填写等级")
        return

    def disagreements(label_key):
        out = []
        for rec in records:
            a, b = rec["rule_level"], rec[label_key]
            if ORDER[rec["project"]].index(a) != ORDER[rec["project"]].index(b):
                out.append(rec)
        return out

    exact_rule = sum(1 for r in records if r["rule_level"] == r["rater_level"])
    adj_rule = sum(
        1 for r in records
        if abs(ORDER[r["project"]].index(r["rule_level"]) - ORDER[r["project"]].index(r["rater_level"])) <= 1
    )
    exact_llm = sum(1 for r in records if r["llm_level"] == r["rater_level"])

    collapsed = [(COLLAPSE[r["rule_level"]], COLLAPSE[r["rater_level"]]) for r in records]
    collapsed_idx = []
    for r in records:
        order3 = ["低", "中", "高"]
        collapsed_idx.append((order3.index(COLLAPSE[r["rule_level"]]), order3.index(COLLAPSE[r["rater_level"]])))

    result = {
        "experiment": {
            "cases": len(records),
            "rater": args.rater,
            "design": "10 个案例取自 5.7 的 20 例，隐藏规则与模型结论；等级选项按项目给出",
        },
        "agreement": {
            "rater_vs_rule_exact": exact_rule,
            "rater_vs_rule_exact_rate": round(exact_rule / len(records), 4),
            "rater_vs_rule_adjacent": adj_rule,
            "rater_vs_rule_adjacent_rate": round(adj_rule / len(records), 4),
            "rater_vs_llm_exact": exact_llm,
            "rater_vs_llm_exact_rate": round(exact_llm / len(records), 4),
            "cohen_kappa_collapsed3": kappa(collapsed),
            "weighted_kappa_ordinal": weighted_kappa(collapsed_idx, 3),
        },
        "rule_vs_llm_on_same_cases": {
            "exact": sum(1 for r in records if r["rule_level"] == r["llm_level"]),
            "n": len(records),
        },
        "disagreements_with_rule": disagreements("rater_level"),
        "records": records,
    }

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / "blind_review_result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    agree = result["agreement"]
    lines = [
        "# 盲评结果（第二位评分者）",
        "",
        f"- 案例数：{len(records)}（取自 5.7 的 20 例，隐藏系统结论）",
        f"- 与规则引擎完全一致：{exact_rule}/{len(records)}（{agree['rater_vs_rule_exact_rate'] * 100:.0f}%）",
        f"- 与规则引擎相邻一致：{adj_rule}/{len(records)}（{agree['rater_vs_rule_adjacent_rate'] * 100:.0f}%）",
        f"- 与模型完全一致：{exact_llm}/{len(records)}（{agree['rater_vs_llm_exact_rate'] * 100:.0f}%）",
        f"- Cohen's κ（折叠为三档）：{agree['cohen_kappa_collapsed3']}",
        f"- 线性加权 κ：{agree['weighted_kappa_ordinal']}",
        "",
        "## 不一致明细（评分者 vs 规则）",
        "",
    ]
    if result["disagreements_with_rule"]:
        lines += ["| 案例 | 项目 | 规则 | 评分者 | 模型 |", "|---|---|---|---|---|"]
        for d in result["disagreements_with_rule"]:
            lines.append(
                f"| {d['case_id']} | {d['project']} | {d['rule_level']} | {d['rater_level']} | {d['llm_level']} |"
            )
    else:
        lines.append("无不一致。")
    (RESULTS_DIR / "blind_review_result.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("\n".join(lines))
    print(f"\n已写出：{RESULTS_DIR / 'blind_review_result.json'}")
    print(f"已写出：{RESULTS_DIR / 'blind_review_result.md'}")


if __name__ == "__main__":
    main()
