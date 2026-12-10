"""汇总评分表，计算三种问答方式的对比指标。

读取 data/results/scoring_sheet.csv（需已由人工填写评分列），
结合 data/results/raw_outputs.jsonl 中的耗时，输出：

    data/results/metrics.json   供 /api/evaluation/* 接口与前端展示
    data/results/metrics.csv    论文中的对比表（可直接转表格）

口径与抽样规则见 data/test/evaluation_rules.md。

用法（在 backend 目录下）：
    python scripts/aggregate_metrics.py
"""

import csv
import json
import sys
from datetime import datetime
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR / "scripts"))

from eval_utils import load_json, load_jsonl  # noqa: E402

SHEET = PROJECT_ROOT / "data" / "results" / "scoring_sheet.csv"
SHEET_SCORED = PROJECT_ROOT / "data" / "results" / "scoring_sheet_scored.csv"
RAW = PROJECT_ROOT / "data" / "results" / "raw_outputs.jsonl"
MANIFEST = PROJECT_ROOT / "data" / "results" / "manifest.json"
METRICS_JSON = PROJECT_ROOT / "data" / "results" / "metrics.json"
METRICS_CSV = PROJECT_ROOT / "data" / "results" / "metrics.csv"

METHOD_LABELS = {
    "llm": "LLM 直答（对照）",
    "rag": "普通 RAG",
    "graphrag": "GraphRAG 联合检索",
}

REQUIRED_IN_SCOPE = ("accuracy", "hallucination")
REQUIRED_OUT_SCOPE = ("refusal",)


def read_sheet() -> list[dict]:
    """优先读取已人工填写的 scoring_sheet.csv；若其评分列为空，则回退到
    apply_scores.py 生成的 scoring_sheet_scored.csv（AI 初评结果）。"""
    with SHEET.open("r", encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    filled = any((row.get("accuracy") or "").strip() or (row.get("refusal") or "").strip() for row in rows)
    if filled or not SHEET_SCORED.exists():
        return rows
    with SHEET_SCORED.open("r", encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def fnum(value: str):
    value = (value or "").strip()
    if value == "":
        return None
    try:
        return float(value)
    except ValueError:
        return None


def mean(values: list[float]):
    return round(sum(values) / len(values), 4) if values else None


def main() -> int:
    if not SHEET.exists():
        print(f"[失败] 找不到评分表：{SHEET}，请先运行 build_scoring_sheet.py")
        return 1

    rows = read_sheet()
    raw_rows = load_jsonl(RAW) if RAW.exists() else []
    manifest = load_json(MANIFEST) if MANIFEST.exists() else {}

    # 未填写的必填项检查
    missing = []
    for row in rows:
        required = REQUIRED_OUT_SCOPE if row["in_scope"] == "0" else REQUIRED_IN_SCOPE
        for field in required:
            if fnum(row.get(field, "")) is None:
                missing.append(f'{row["question_id"]}/{row["method"]} 缺 {field}')
    if missing:
        print(f"[失败] 评分表还有 {len(missing)} 处未填写，例如：")
        for item in missing[:10]:
            print("   ", item)
        print("       请按 data/test/evaluation_rules.md 完成评分后重试")
        return 1

    latency_by_method: dict[str, list[int]] = {}
    for rec in raw_rows:
        latency_by_method.setdefault(rec["method"], []).append(rec.get("latency_ms", 0))

    methods = []
    for method in ("llm", "rag", "graphrag"):
        subset = [r for r in rows if r["method"] == method]
        in_scope = [r for r in subset if r["in_scope"] == "1"]
        out_scope = [r for r in subset if r["in_scope"] == "0"]
        sampled = [r for r in subset if r["sampled"] == "1"]

        accuracy = mean([fnum(r["accuracy"]) for r in in_scope if fnum(r["accuracy"]) is not None])
        hallucination = mean([fnum(r["hallucination"]) for r in in_scope if fnum(r["hallucination"]) is not None])
        refusal = mean([fnum(r["refusal"]) for r in out_scope if fnum(r["refusal"]) is not None])
        faithfulness = mean([fnum(r["faithfulness"]) for r in sampled if fnum(r["faithfulness"]) is not None])
        citation = mean([fnum(r["citation_accuracy"]) for r in sampled if fnum(r["citation_accuracy"]) is not None])
        lat = latency_by_method.get(method, [])

        methods.append(
            {
                "method": method,
                "label": METHOD_LABELS[method],
                "accuracy": accuracy,
                "hallucinationRate": hallucination,
                "faithfulness": faithfulness,
                "citationAccuracy": citation,
                "refusalRate": refusal,
                "avgLatencyMs": round(sum(lat) / len(lat)) if lat else None,
                "counts": {
                    "inScope": len(in_scope),
                    "outOfScope": len(out_scope),
                    "sampled": len(sampled),
                    "faithfulnessScored": len([r for r in sampled if fnum(r["faithfulness"]) is not None]),
                    "citationScored": len([r for r in sampled if fnum(r["citation_accuracy"]) is not None]),
                },
            }
        )

    metrics = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "test_set": {
            "file": "data/test/test_set.json",
            "version": manifest.get("test_set_version", "v1.0"),
            "sha256": manifest.get("test_set_sha256"),
            "questions": manifest.get("question_count", 50),
        },
        "experiment": {
            "model": manifest.get("model"),
            "temperature": manifest.get("temperature"),
            "max_tokens": manifest.get("max_tokens"),
            "started_at": manifest.get("started_at"),
            "finished_at": manifest.get("finished_at"),
            "elapsed_seconds": manifest.get("elapsed_seconds"),
            "calls": manifest.get("calls"),
            "failed_calls": manifest.get("failed_calls"),
            "retrieval": manifest.get("retrieval"),
        },
        "scoring": {
            "rules": "data/test/evaluation_rules.md",
            "sampledQuestionIds": sorted({r["question_id"] for r in rows if r["sampled"] == "1"}),
            "sources": sorted({r.get("score_source", "") for r in rows if r.get("score_source")}),
        },
        "metrics": methods,
    }
    METRICS_JSON.write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")

    header = ["方法", "回答准确率", "幻觉率", "忠实度", "引用准确率", "拒答合理率", "平均耗时(ms)", "在库题数", "拒答题数"]
    with METRICS_CSV.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(header)
        for m in methods:
            def pct(v):
                return "" if v is None else f"{v * 100:.1f}%"

            writer.writerow(
                [
                    m["label"], pct(m["accuracy"]), pct(m["hallucinationRate"]), pct(m["faithfulness"]),
                    pct(m["citationAccuracy"]), pct(m["refusalRate"]), m["avgLatencyMs"],
                    m["counts"]["inScope"], m["counts"]["outOfScope"],
                ]
            )

    print("=== 三方法指标对比 ===")
    print(f'{"方法":<20}{"准确率":>8}{"幻觉率":>8}{"忠实度":>8}{"引用准确":>8}{"拒答":>8}{"耗时ms":>9}')
    for m in methods:
        def fmt(v):
            return "  —  " if v is None else f"{v * 100:5.1f}%"

        print(
            f'{m["label"]:<20}{fmt(m["accuracy"]):>8}{fmt(m["hallucinationRate"]):>8}'
            f'{fmt(m["faithfulness"]):>8}{fmt(m["citationAccuracy"]):>8}{fmt(m["refusalRate"]):>8}'
            f'{m["avgLatencyMs"] or 0:>9}'
        )
    print(f"\n已写出：{METRICS_JSON}")
    print(f"已写出：{METRICS_CSV}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
