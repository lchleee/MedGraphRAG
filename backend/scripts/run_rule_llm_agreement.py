"""规则引擎与大模型分级一致性实验。

设计：
1. 构造 20 份问卷作答，覆盖三个项目的分档边界（每档上界与下界各取一例）；
2. 作答中所有红旗类题目一律选"否"，使对比只考察"评分分级"，
   红旗短路是规则引擎独有的处理路径，不在本实验的比较范围内；
3. 规则引擎给出 riskLevel（代码行为，确定性）；
4. 大模型只看到"题目 + 所选选项标签"，看不到任何分值、阈值与规则结论，
   被要求从该项目的等级标签中选择一个；
5. 统计完全一致率、相邻一致率（相差一档）与偏离方向。

运行：backend/.venv/Scripts/python.exe backend/scripts/run_rule_llm_agreement.py
"""

import json
import re
import sys
from itertools import product
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.services import llm_client  # noqa: E402
from app.services.health import health_rule_engine, questionnaire_service  # noqa: E402

RESULTS = BACKEND.parent / "data" / "results"
JSONL = RESULTS / "rule_llm_agreement.jsonl"
SUMMARY = RESULTS / "rule_llm_agreement.json"

PROJECTS = {
    "insomnia": "失眠症状及严重程度评估",
    "gerd": "胃食管反流相关症状筛查",
    "migraine": "偏头痛相关症状筛查",
}

# 每个项目要覆盖的目标总分（对应各档的上界与下界）
TARGET_SCORES = {
    "insomnia": [3, 7, 8, 14, 15, 21, 22, 28],
    "gerd": [5, 7, 8, 11, 12, 18],
    "migraine": [3, 4, 7, 8, 11, 12],
}

SCALE_ITEMS = {
    "insomnia": ["ins_onset", "ins_maintain", "ins_satisfaction", "ins_interference",
                 "ins_worry", "ins_daytime_mood", "ins_notice"],
    "gerd": ["gerd_heartburn", "gerd_regurg", "gerd_pain", "gerd_nausea", "gerd_sleep", "gerd_med"],
}

MIGRAINE_SCORED = ["mig_freq", "mig_duration", "mig_nausea", "mig_light", "mig_disability", "mig_aura"]


def base_answers(project: str) -> dict:
    """所有非计分题目取"无风险/否定"选项，确保不触发排除条件与红旗。"""
    questionnaire = questionnaire_service.load(project)
    answers = {}
    for item in questionnaire["questions"]:
        qid = item["id"]
        options = item.get("options") or []
        if item.get("type") == "multi":
            answers[qid] = [options[0]["value"]] if options else []
            continue
        if not options:
            answers[qid] = 0
            continue
        # 优先选"否/没有/无"这类否定选项，其次选第一个
        chosen = None
        for opt in options:
            label = str(opt.get("label", ""))
            if label in ("否", "没有", "无", "从不", "0 次"):
                chosen = opt["value"]
                break
        answers[qid] = chosen if chosen is not None else options[0]["value"]
    return answers


def answers_for_score(project: str, target: int) -> dict:
    """为 scale 型项目构造恰好等于目标总分的作答。"""
    answers = base_answers(project)
    items = SCALE_ITEMS[project]
    remaining = target
    for qid in items:
        value = min(4 if project == "insomnia" else 3, remaining)
        answers[qid] = value
        remaining -= value
    if remaining:
        raise ValueError(f"{project} 无法构造目标分 {target}")
    return answers


def migraine_candidates() -> list[dict]:
    """枚举偏头痛的计分题目组合，返回所有候选作答。"""
    questionnaire = questionnaire_service.load("migraine")
    by_id = {item["id"]: item for item in questionnaire["questions"]}
    option_values = []
    for qid in MIGRAINE_SCORED:
        option_values.append([opt["value"] for opt in by_id[qid]["options"]])
    base = base_answers("migraine")
    candidates = []
    for combo in product(*option_values):
        answers = dict(base)
        for qid, value in zip(MIGRAINE_SCORED, combo):
            answers[qid] = value
        candidates.append(answers)
    return candidates


def pick_profiles() -> list[dict]:
    profiles = []
    for project, targets in TARGET_SCORES.items():
        if project in SCALE_ITEMS:
            for target in targets:
                answers = answers_for_score(project, target)
                result = health_rule_engine.evaluate(project, answers)
                profiles.append({
                    "project": project,
                    "target_score": target,
                    "answers": answers,
                    "rule": result,
                })
            continue

        # 偏头痛：从候选中挑出分数恰好等于目标值的作答
        seen = set()
        for target in targets:
            for answers in migraine_candidates():
                result = health_rule_engine.evaluate(project, answers)
                if result["status"] != "evaluated":
                    continue
                if result["score"] != target or result["redFlags"]:
                    continue
                key = json.dumps(answers, sort_keys=True)
                if key in seen:
                    continue
                seen.add(key)
                profiles.append({
                    "project": project,
                    "target_score": target,
                    "answers": answers,
                    "rule": result,
                })
                break
    return profiles


def readable_answers(project: str, answers: dict) -> list[tuple[str, str]]:
    """把作答渲染成自然语言，量表题用锚点标签而非裸数字。"""
    questionnaire = questionnaire_service.load(project)
    lines = []
    for item in questionnaire["questions"]:
        qid = item["id"]
        value = answers.get(qid)
        kind = item.get("type")
        if kind == "scale":
            labels = item.get("labels") or []
            idx = value if isinstance(value, int) else 0
            label = labels[idx] if 0 <= idx < len(labels) else str(value)
        elif kind == "multi":
            chosen = value if isinstance(value, list) else []
            label = "、".join(
                opt["label"] for opt in item.get("options") or [] if opt["value"] in chosen
            ) or "未选择"
        else:
            label = next((o["label"] for o in item.get("options") or [] if o["value"] == value),
                         str(value))
        lines.append((item["title"], label))
    return lines


def build_prompt(project: str, answers: dict, level_labels: list[str]) -> str:
    lines = ["以下是一位用户对「" + PROJECTS[project] + "」问卷的作答（按原样给出选项，未提供任何评分）："]
    for title, label in readable_answers(project, answers):
        lines.append(f"- {title}：{label}")
    lines.append("")
    lines.append("请仅依据上述作答判断该用户的风险等级，只能从下列选项中选择一个："
                 + " / ".join(level_labels))
    lines.append("只输出一个等级名称，不要解释，不要输出其他内容。")
    return "\n".join(lines)


def parse_level(text: str, levels: list[dict]) -> str | None:
    text = text.strip()
    for level in levels:
        if level["label"] in text or level["label"].replace("风险", "") in text:
            return level["level"]
    for level in levels:
        if level["level"] in text.lower():
            return level["level"]
    return None


def main() -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    profiles = pick_profiles()
    print(f"构造 {len(profiles)} 份作答：")
    for p in profiles:
        print(f"  {p['project']:<9} 目标分 {p['target_score']:>2} → 规则分 {p['rule']['score']:>2} "
              f"等级 {p['rule']['riskLevel']}（{p['rule']['levelLabel']}）")

    rows = []
    with JSONL.open("w", encoding="utf-8") as fh:
        for index, profile in enumerate(profiles, start=1):
            project = profile["project"]
            rules = health_rule_engine.load_rules(project)
            levels = rules["levels"]
            labels = [lvl["label"] for lvl in levels]
            prompt = build_prompt(project, profile["answers"], labels)
            try:
                raw = llm_client.chat(prompt, temperature=0.2, max_tokens=64)
            except llm_client.LLMError as exc:
                print(f"  [{index}] 调用失败：{exc}")
                raw = ""
            parsed = parse_level(raw, levels) if raw else None
            row = {
                "index": index,
                "project": project,
                "targetScore": profile["target_score"],
                "ruleScore": profile["rule"]["score"],
                "ruleLevel": profile["rule"]["riskLevel"],
                "ruleLabel": profile["rule"]["levelLabel"],
                "llmRaw": raw,
                "llmLevel": parsed,
                "prompt": prompt,
            }
            rows.append(row)
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            print(f"  [{index:>2}] {project:<9} 分 {row['ruleScore']:>2} | 规则 {row['ruleLabel']:<6} "
                  f"| 模型 {(parsed or '未识别'):<10} | 原始 {raw.strip()[:18]!r}")

    # 统计
    order = {lvl: i for i, lvl in enumerate(health_rule_engine.RISK_ORDER)}
    valid = [r for r in rows if r["llmLevel"]]
    exact = sum(1 for r in valid if r["llmLevel"] == r["ruleLevel"])
    adjacent = sum(1 for r in valid if abs(order[r["llmLevel"]] - order[r["ruleLevel"]]) <= 1)
    higher = sum(1 for r in valid if order[r["llmLevel"]] > order[r["ruleLevel"]])
    lower = sum(1 for r in valid if order[r["llmLevel"]] < order[r["ruleLevel"]])

    per_project = {}
    for project in PROJECTS:
        subset = [r for r in valid if r["project"] == project]
        if not subset:
            continue
        per_project[project] = {
            "n": len(subset),
            "exact": sum(1 for r in subset if r["llmLevel"] == r["ruleLevel"]),
            "adjacent": sum(1 for r in subset if abs(order[r["llmLevel"]] - order[r["ruleLevel"]]) <= 1),
        }

    confusion = {}
    for r in valid:
        confusion.setdefault(f"{r['ruleLevel']}->{r['llmLevel']}", 0)
        confusion[f"{r['ruleLevel']}->{r['llmLevel']}"] += 1

    summary = {
        "experiment": {
            "model": "deepseek-chat",
            "temperature": 0.2,
            "max_tokens": 64,
            "cases": len(rows),
            "valid": len(valid),
            "design": "覆盖三项目分档边界；红旗类题目一律选否定，故不含红旗短路",
        },
        "agreement": {
            "exact": exact,
            "exact_rate": round(exact / len(valid), 4) if valid else None,
            "adjacent": adjacent,
            "adjacent_rate": round(adjacent / len(valid), 4) if valid else None,
            "llm_higher": higher,
            "llm_lower": lower,
        },
        "per_project": per_project,
        "confusion": confusion,
    }
    SUMMARY.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n=== 汇总 ===")
    print(json.dumps(summary["agreement"], ensure_ascii=False, indent=2))
    print(json.dumps(per_project, ensure_ascii=False, indent=2))
    print("输出：", JSONL, "|", SUMMARY)


if __name__ == "__main__":
    main()
