"""生成论文统计图（示意图由 diagrams.py + render_html.js 生成）。

输出到 docs/figures/。字号按“最终以 15cm 宽排入 A4”反推，
正文标签不小于 10pt，避免排入论文后显得过小。

运行：backend/.venv/Scripts/python.exe docs/figures/make_figures.py
"""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent.parent
RESULTS = ROOT / "data" / "results"

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams.update(
    {
        "font.size": 11,
        "axes.labelsize": 11,
        "xtick.labelsize": 10.5,
        "ytick.labelsize": 10.5,
        "legend.fontsize": 10.5,
        "figure.dpi": 200,
        "savefig.dpi": 200,
        "savefig.bbox": "tight",
        "savefig.pad_inches": 0.08,
    }
)

TEAL = "#0e7c7b"
BLUE = "#2f6fb3"
AMBER = "#d98500"
GREY = "#94a3b8"
RED = "#c0504d"
LIGHT_BLUE = "#5b8fc9"
LIGHT_GREEN = "#8fb8a8"


def fig_main_results():
    metrics = json.loads((RESULTS / "metrics.json").read_text(encoding="utf-8"))["metrics"]
    keys = ["accuracy", "faithfulness", "citationAccuracy", "refusalRate"]
    names = ["回答准确率", "忠实度", "引用准确率", "拒答合理率"]
    colors = [GREY, BLUE, TEAL]

    fig, ax = plt.subplots(figsize=(8.8, 4.9))
    n = len(keys)
    width = 0.78 / len(metrics)
    for i, m in enumerate(metrics):
        vals = [(m.get(k) * 100 if m.get(k) is not None else 0) for k in keys]
        xs = [j + i * width - 0.39 + width / 2 for j in range(n)]
        bars = ax.bar(xs, vals, width * 0.9, label=m["label"], color=colors[i], edgecolor="white")
        for bar, raw in zip(bars, [m.get(k) for k in keys]):
            if raw is None:
                bar.set_hatch("//")
                bar.set_facecolor("white")
                ax.text(bar.get_x() + bar.get_width() / 2, 3, "N/A", ha="center",
                        fontsize=9, color="#6b7280")
            else:
                ax.text(bar.get_x() + bar.get_width() / 2, raw * 100 + 2, f"{raw * 100:.1f}",
                        ha="center", fontsize=9.5, color="#111827")
    ax.set_xticks(range(n))
    ax.set_xticklabels(names)
    ax.set_ylabel("百分比 / %")
    ax.set_ylim(0, 114)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", linestyle=":", color="#d5dbe1")
    ax.set_axisbelow(True)
    ax.legend(frameon=False, ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.13))
    fig.tight_layout()
    fig.savefig(OUT / "fig5-1-main-results.png", facecolor="white")
    plt.close(fig)


def fig_ablation():
    data = json.loads((RESULTS / "ablation.json").read_text(encoding="utf-8"))["conditions"]
    labels = ["完整\nGraphRAG", "去图谱\n事实", "普通\nRAG", "RAG+\n别名扩展", "去意图\n过滤"]
    order = ["graphrag", "graphrag_no_graph", "rag", "rag_alias", "graphrag_no_intent"]
    values = {c["condition"]: c["mean_score"] for c in data}
    vals = [values[k] for k in order]
    colors = [TEAL, RED, BLUE, LIGHT_BLUE, LIGHT_GREEN]

    fig, ax = plt.subplots(figsize=(8.4, 4.7))
    bars = ax.bar(labels, vals, color=colors, width=0.58, edgecolor="white")
    base = values["graphrag"]
    for bar, v, key in zip(bars, vals, order):
        ax.text(bar.get_x() + bar.get_width() / 2, v + 0.02, f"{v:.3f}", ha="center", fontsize=10.5)
        if key != "graphrag":
            ax.text(bar.get_x() + bar.get_width() / 2, v / 2, f"{(v - base) * 100:+.1f} pt",
                    ha="center", va="center", fontsize=10, color="white", weight="bold")
    ax.set_ylim(0, 1.16)
    ax.set_ylabel("平均得分（0 / 0.5 / 1 的均值）")
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", linestyle=":", color="#d5dbe1")
    ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(OUT / "fig5-2-ablation.png", facecolor="white")
    plt.close(fig)


def fig_citation_dist():
    data = json.loads((RESULTS / "citation_eval.json").read_text(encoding="utf-8"))
    s = data["sentences"]
    total = s["total"]
    parts = [
        ("模型逐句标注", s["explicit"], TEAL),
        ("字面高重合", s["inferred"], LIGHT_BLUE),
        ("部分重合", s["partial"], AMBER),
        ("无直接依据", s["none"], "#c9d1d9"),
    ]
    fig, ax = plt.subplots(figsize=(8.8, 2.5))
    left = 0
    for name, count, color in parts:
        ax.barh([0], [count], left=left, color=color, edgecolor="white", height=0.52, label=name)
        pct = count / total * 100
        ax.text(left + count / 2, 0, f"{count}\n{pct:.1f}%", ha="center", va="center", fontsize=9.5,
                color="white" if color != "#c9d1d9" else "#374151")
        left += count
    ax.set_xlim(0, total)
    ax.set_yticks([])
    ax.set_xlabel(f"句子数（共 {total} 句）")
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.legend(frameon=False, ncol=4, loc="upper center", bbox_to_anchor=(0.5, 1.42))
    fig.tight_layout()
    fig.savefig(OUT / "fig5-3-citation.png", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    fig_main_results()
    fig_ablation()
    fig_citation_dist()
    print("charts written to", OUT)
