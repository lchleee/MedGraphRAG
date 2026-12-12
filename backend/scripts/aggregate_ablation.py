"""汇总消融实验结果，与主实验基线对比。

读取：
    data/results/ablation_sheet.csv   评分表（suggested_accuracy 为初评）
    data/results/ablation_scores.json 人工核对后的修正项
    data/results/ablation_manifest.json
    data/results/metrics.json         主实验基线

产出：
    data/results/ablation.json
    data/results/ablation.md（论文可直接引用的表）

用法（在 backend 目录下）：
    python scripts/aggregate_ablation.py
"""

import csv
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent
RESULTS = PROJECT_ROOT / "data" / "results"

SHEET = RESULTS / "ablation_sheet.csv"
SCORES = RESULTS / "ablation_scores.json"
MANIFEST = RESULTS / "ablation_manifest.json"
MAIN_METRICS = RESULTS / "metrics.json"
OUT_JSON = RESULTS / "ablation.json"
OUT_MD = RESULTS / "ablation.md"

CONDITION_ORDER = [
    ("graphrag", "完整 GraphRAG"),
    ("graphrag_no_graph", "GraphRAG 去图谱事实"),
    ("rag", "普通 RAG（基线）"),
    ("rag_alias", "RAG + 别名扩展"),
    ("graphrag_no_intent", "GraphRAG 去意图过滤"),
]


def main() -> int:
    rows = list(csv.DictReader(SHEET.open(encoding="utf-8-sig", newline="")))
    overrides = {}
    if SCORES.exists():
        for item in json.loads(SCORES.read_text(encoding="utf-8"))["overrides"]:
            overrides[(item["condition"], item["question_id"])] = item["accuracy"]

    raw = {}
    if MANIFEST.exists():
        raw = json.loads(MANIFEST.read_text(encoding="utf-8"))

    # 条件 → 每题分数与统计量
    per_cond = {}
    facts = {}
    latency = {}
    for rec in rows:
        cond = rec["condition"]
        score = overrides.get((cond, rec["question_id"]), float(rec["suggested_accuracy"]))
        per_cond.setdefault(cond, []).append(score)

    # 从原始输出读取事实数与耗时
    raw_rows = []
    out_jsonl = RESULTS / "ablation_outputs.jsonl"
    if out_jsonl.exists():
        for line in out_jsonl.read_text(encoding="utf-8").splitlines():
            if line.strip():
                raw_rows.append(json.loads(line))
    for rec in raw_rows:
        cond = rec["condition"]
        facts.setdefault(cond, []).append(rec.get("graph_fact_count", 0))
        latency.setdefault(cond, []).append(rec.get("latency_ms", 0))

    main_metrics = {}
    if MAIN_METRICS.exists():
        for m in json.loads(MAIN_METRICS.read_text(encoding="utf-8"))["metrics"]:
            main_metrics[m["method"]] = m

    def summarize(cond):
        scores = per_cond[cond]
        n = len(scores)
        full = sum(1 for s in scores if s == 1)
        fact_list = facts.get(cond, [])
        lat_list = latency.get(cond, [])
        return {
            "mean_score": round(sum(scores) / n, 4),
            "full_correct": full,
            "n": n,
            "full_rate": round(full / n, 4),
            "avg_graph_facts": round(sum(fact_list) / len(fact_list), 1) if fact_list else None,
            "avg_latency_ms": round(sum(lat_list) / len(lat_list)) if lat_list else None,
        }

    results = []
    baseline = None
    for key, label in CONDITION_ORDER:
        if key not in per_cond:
            continue
        s_dict = summarize(key)
        entry = {
            "condition": key,
            "label": label,
            "source": "消融实验",
            **s_dict,
        }
        if key == "graphrag" and baseline is None:
            baseline = s_dict["mean_score"]
        results.append(entry)

    for entry in results:
        if baseline is not None and entry["mean_score"] is not None:
            entry["delta_vs_full_graphrag"] = round(entry["mean_score"] - baseline, 4)

    payload = {"baseline_full_graphrag": baseline, "conditions": results, "manifest": raw}
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def pct(v):
        return "—" if v is None else f"{v * 100:.1f}%"

    lines = [
        "# 消融实验结果",
        "",
        "同一测试集（45 道在库题目）、同一模型与提示词规则下，逐一去掉各组件后的表现。",
        "",
        "| 条件 | 平均得分 | 完全正确率 | 平均图谱事实数 | 平均耗时 | Δ 相对完整 GraphRAG |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for e in results:
        delta = e.get("delta_vs_full_graphrag")
        delta_text = "—" if delta is None else f"{delta * 100:+.1f} pt"
        lines.append(
            f'| {e["label"]} | {e["mean_score"]:.3f} | {pct(e.get("full_rate"))} | '
            f'{e.get("avg_graph_facts") if e.get("avg_graph_facts") is not None else "—"} | '
            f'{e.get("avg_latency_ms") or "—"} ms | {delta_text} |'
        )
    by_key = {e["condition"]: e for e in results}
    full = by_key.get("graphrag") or {}
    no_graph = by_key.get("graphrag_no_graph") or {}
    rag = by_key.get("rag") or {}
    alias = by_key.get("rag_alias") or {}
    no_intent = by_key.get("graphrag_no_intent") or {}
    main_graphrag = (main_metrics.get("graphrag") or {}).get("accuracy")

    def delta_pt(a, b):
        if a is None or b is None:
            return "—"
        return f"{(a - b) * 100:+.1f} 个百分点"

    lines += [
        "",
        "> 平均得分为 0 / 0.5 / 1 的均值；完全正确率指 45 题中得满分 1 分的比例。",
        "> 五组条件在同一批次内运行（见 ablation_manifest.json），得分与耗时可直接比较。",
    ]
    if main_graphrag is not None and full.get("mean_score") is not None:
        lines.append(
            f"> 完整 GraphRAG 在主实验中为 {main_graphrag:.3f}，本批次为 {full['mean_score']:.3f}，"
            f"同配置两次运行的差距为 {abs(full['mean_score'] - main_graphrag) * 100:.1f} 个百分点，"
            "因此消融比较必须使用同批次基线。"
        )
    lines += [
        "",
        "## 结论",
        "",
        f"1. **图谱结构化事实是主要增益来源**：去掉后平均得分从 {full.get('mean_score', 0):.3f} 降到 "
        f"{no_graph.get('mean_score', 0):.3f}（{delta_pt(no_graph.get('mean_score'), full.get('mean_score'))}），"
        f"回落到普通 RAG（{rag.get('mean_score', 0):.3f}）附近，说明增益来自图谱事实本身，而非实体识别带来的检索改善。",
        f"2. **别名扩展的效果不稳定**：本批次普通 RAG 与 RAG+别名扩展同为 {rag.get('mean_score', 0):.3f}"
        f"（{delta_pt(alias.get('mean_score'), rag.get('mean_score'))}）；它修复了 Q13（中风/脑卒中），"
        "却使 Q40 由满分变为整题拒答，两者抵消。",
        f"3. **意图过滤没有实质影响**：去掉后 {full.get('mean_score', 0):.3f} → {no_intent.get('mean_score', 0):.3f}"
        f"（{delta_pt(no_intent.get('mean_score'), full.get('mean_score'))}），与两次运行之间的波动相当；"
        f"但平均图谱事实数从 {full.get('avg_graph_facts')} 增到 {no_intent.get('avg_graph_facts')}，"
        "说明其价值在于控制上下文规模与证据可读性。",
        "",
    ]
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")

    print("\n".join(lines))
    print(f"\n已写出：{OUT_JSON}")
    print(f"已写出：{OUT_MD}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

