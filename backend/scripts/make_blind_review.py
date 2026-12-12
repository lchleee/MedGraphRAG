"""生成盲评工具包：10 个案例，隐藏规则与模型结论，供第二位评分者独立定级。

产出（data/review/）：
- blind_review.html   可直接打开/打印，每例一栏，勾选等级
- blind_review.csv    填表用，rater_level 列留空
- blind_review_key.json  标准答案（规则等级与模型等级），评分脚本用，不给评分者看

用法：backend/.venv/Scripts/python.exe backend/scripts/make_blind_review.py
"""

import csv
import json
import random
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
RAW = ROOT / "data" / "results" / "rule_llm_agreement.jsonl"
OUT_DIR = ROOT / "data" / "review"

# 目标覆盖：三个项目 × 各档位，共 10 例
TARGETS = [
    ("insomnia", "low"), ("insomnia", "moderate"), ("insomnia", "very_high"),
    ("gerd", "low"), ("gerd", "moderate"), ("gerd", "high"),
    ("migraine", "low"), ("migraine", "moderate"), ("migraine", "high"), ("migraine", "high"),
]

LEVEL_LABELS = {
    "insomnia": ["低", "中", "较重", "重"],
    "gerd": ["低", "中", "高"],
    "migraine": ["低", "中", "高"],
}


def pick_cases(rows: list[dict]) -> list[dict]:
    used: set[int] = set()
    picked: list[dict] = []
    for project, level in TARGETS:
        for row in rows:
            if row["index"] in used:
                continue
            if row["project"] != project or row["ruleLevel"] != level:
                continue
            used.add(row["index"])
            picked.append(row)
            break
    return picked


def answers_text(prompt: str) -> str:
    """去掉提示词末尾的指令行，只留作答。"""
    lines = [line for line in prompt.splitlines() if line.strip()]
    keep = []
    for line in lines:
        if line.startswith("请仅依据") or line.startswith("只输出"):
            break
        keep.append(line)
    # 去掉首行标题（含「」项目名）
    return "\n".join(keep[1:]) if len(keep) > 1 else "\n".join(keep)


def main() -> None:
    rows = [json.loads(line) for line in RAW.read_text(encoding="utf-8").splitlines() if line.strip()]
    cases = pick_cases(rows)
    if len(cases) != len(TARGETS):
        print(f"[警告] 只选出 {len(cases)} 例（目标 {len(TARGETS)}）")
    random.Random(20261212).shuffle(cases)
    labels = [f"B{i:02d}" for i in range(1, len(cases) + 1)]

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    key = {}
    csv_rows = []
    for label, case in zip(labels, cases):
        body = answers_text(case["prompt"])
        project = case["project"]
        key[label] = {
            "project": project,
            "rule_level": case["ruleLevel"],
            "rule_label": case["ruleLabel"],
            "rule_score": case["ruleScore"],
            "llm_level": case["llmLevel"],
            "options": LEVEL_LABELS[project],
            "source_index": case["index"],
        }
        csv_rows.append({
            "case_id": label,
            "project": project,
            "answers": body.replace("\n", " / "),
            "rater_level": "",
            "note": "",
        })

    with (OUT_DIR / "blind_review.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["case_id", "project", "answers", "rater_level", "note"])
        writer.writeheader()
        writer.writerows(csv_rows)
    (OUT_DIR / "blind_review_key.json").write_text(
        json.dumps(key, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    blocks = []
    for label, case in zip(labels, cases):
        project = case["project"]
        options = " / ".join(LEVEL_LABELS[project])
        body = answers_text(case["prompt"]).replace("\n", "<br>")
        blocks.append(
            f'<div class="case"><div class="head">案例 {label}'
            f'<span class="opt">可选等级：{options}</span></div>'
            f'<div class="body">{body}</div>'
            f'<div class="ans">我的判断：<span class="blank"></span></div></div>'
        )
    html = f"""<!doctype html><html><head><meta charset="utf-8">
<title>健康评估分级盲评表</title>
<style>
body {{ font-family: "Microsoft YaHei", serif; margin: 32px auto; max-width: 820px; color: #111; }}
h1 {{ font-size: 20px; }}
.tip {{ font-size: 13px; color: #444; line-height: 1.7; margin-bottom: 18px; }}
.case {{ border: 1px solid #bbb; border-radius: 6px; padding: 12px 16px; margin-bottom: 14px; }}
.head {{ font-weight: 700; font-size: 15px; margin-bottom: 8px; }}
.opt {{ float: right; font-weight: 400; font-size: 13px; color: #555; }}
.body {{ font-size: 13px; line-height: 1.8; }}
.ans {{ margin-top: 10px; font-size: 14px; }}
.blank {{ display: inline-block; width: 160px; border-bottom: 1px solid #333; }}
</style></head><body>
<h1>健康评估分级盲评表（10 例）</h1>
<div class="tip">
说明：每个案例是一位用户对问卷的作答，请只依据作答判断风险等级（三档或四档，见每例右上）。
本表不含标准答案，也看不到系统结论；请独立判断，无需讨论。<br>
判断完成后，把答案按案例编号填入 <b>blind_review.csv</b> 的 rater_level 列，或直接写在纸上拍照。
</div>
{''.join(blocks)}
</body></html>"""
    (OUT_DIR / "blind_review.html").write_text(html, encoding="utf-8")

    print(f"已生成 {len(cases)} 例盲评材料：")
    for label in labels:
        info = key[label]
        print(f"  {label}  {info['project']:<9} 规则 {info['rule_label']}（{info['rule_score']} 分）"
              f"  模型 {info['llm_level']}")
    print(f"\n输出目录：{OUT_DIR}")
    print("下一步：把 blind_review.html 打印或打开，请一位同学独立填写，再把结果填进 blind_review.csv")


if __name__ == "__main__":
    main()
