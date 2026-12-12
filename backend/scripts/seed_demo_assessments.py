"""生成健康评估的演示数据（用于答辩演示，避免历史记录里混用旧等级标签）。

用法：
    # 1) 先打开前端页面一次，让浏览器拿到会话 Cookie（名称 ha_session）
    # 2) 在浏览器开发者工具 → Application → Cookies 中复制 ha_session 的值
    # 3) 运行：
    backend/.venv/Scripts/python.exe backend/scripts/seed_demo_assessments.py --session <复制到的值>

不带 --session 时写入固定的演示会话 "demo-medgraphrag"，仅用于本地验证。
"""

import argparse
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.services.health.session import _is_valid  # noqa: E402
from app.services.health import (  # noqa: E402
    health_knowledge_service,
    health_report_service,
    health_rule_engine,
    questionnaire_service,
    repository,
)

DEMO_SESSION = "5e1c9d2f7a4b4c8e9f0a1b2c3d4e5f60"

SCALE_ITEMS = {
    "insomnia": ["ins_onset", "ins_maintain", "ins_satisfaction", "ins_interference",
                 "ins_worry", "ins_daytime_mood", "ins_notice"],
    "gerd": ["gerd_heartburn", "gerd_regurg", "gerd_pain", "gerd_nausea", "gerd_sleep", "gerd_med"],
}

# (项目, 覆盖项, 结构化症状)
CASES = [
    ("migraine",
     {"mig_freq": "1-2", "mig_duration": "4to72h", "mig_nausea": "sometimes",
      "mig_light": "sometimes", "mig_disability": "sometimes", "mig_aura": "no"},
     [{"symptomName": "头痛"}, {"symptomName": "恶心"}]),
    ("migraine",
     {"mig_freq": "3-4", "mig_duration": "4to72h", "mig_nausea": "often",
      "mig_light": "often", "mig_disability": "often", "mig_aura": "yes"},
     [{"symptomName": "头痛"}, {"symptomName": "恶心"}, {"symptomName": "畏光"}]),
    ("insomnia", {"__scale__": [2, 2, 1, 2, 1, 1, 1]}, []),
    ("insomnia", {"__scale__": [4, 4, 3, 4, 3, 3, 3]}, []),
    ("gerd", {"__scale__": [1, 1, 1, 1, 1, 1]}, [{"symptomName": "反酸"}]),
    ("gerd", {"__scale__": [3, 2, 3, 2, 2, 2]},
     [{"symptomName": "反酸"}, {"symptomName": "烧心"}, {"symptomName": "胸痛"}]),
]


def base_answers(project: str) -> dict:
    """所有非计分题目取无风险选项，确保不触发排除条件与红旗。"""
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
        chosen = None
        for opt in options:
            if str(opt.get("label", "")) in ("否", "没有", "无", "从不", "0 次"):
                chosen = opt["value"]
                break
        answers[qid] = chosen if chosen is not None else options[0]["value"]
    return answers


def build_answers(project: str, override: dict) -> dict:
    answers = base_answers(project)
    for key, value in override.items():
        if key == "__scale__":
            for qid, number in zip(SCALE_ITEMS[project], value):
                answers[qid] = number
        else:
            answers[key] = value
    return answers


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--session", default=DEMO_SESSION, help="写入哪个会话（32 位十六进制 UUID）")
    parser.add_argument("--no-report", action="store_true", help="不调用模型生成报告文字")
    args = parser.parse_args()

    if not _is_valid(args.session):
        raise SystemExit("--session 必须是 32 位十六进制 UUID（与浏览器 Cookie 同格式）")
    repository.init_db()
    print(f"写入会话：{args.session}")
    print(f"数据库：{repository.db_path()}")
    print("-" * 78)

    for project, override, symptoms in CASES:
        answers = build_answers(project, override)
        rule = health_rule_engine.evaluate(project, answers)
        if rule["status"] != "evaluated":
            print(f"  跳过：{project} 状态 {rule['status']}")
            continue
        record = repository.create_record(
            session_id=args.session,
            assessment_type=project,
            questionnaire_version=rule["questionnaireVersion"],
            rule_version=rule["ruleVersion"],
            graph_disease_id=None,
        )
        record_id = record["id"]
        knowledge = health_knowledge_service.collect(project, symptoms, rule.get("answersUsed"))
        repository.save_answers(
            record_id,
            [{"questionId": qid, "value": value}
             for qid, value in (rule.get("answersUsed") or {}).items()],
        )
        repository.save_symptoms(record_id, symptoms)
        repository.save_report(record_id, rule["riskLevel"] or "not_applicable", rule, knowledge)
        repository.update_record(
            record_id,
            status="evaluated",
            questionnaire_version=rule["questionnaireVersion"],
            rule_version=rule["ruleVersion"],
        )

        report_status = "未生成"
        if not args.no_report:
            try:
                health_report_service.build(repository.get_record(record_id))
                report_status = "已生成"
            except Exception as exc:  # noqa: BLE001
                report_status = f"生成失败（{type(exc).__name__}）"

        print(f"  {record_id}  {project:<9} 得分 {rule['score']:>2}  "
              f"等级 {rule['levelLabel']:<4}  报告 {report_status}")

    total = repository.count_records(args.session)
    print("-" * 78)
    print(f"当前会话共 {total} 条记录。")
    print("提示：若要在浏览器历史中看到这些记录，--session 必须与浏览器 Cookie ha_session 的值一致。")


if __name__ == "__main__":
    main()
