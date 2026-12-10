"""报告服务测试（模型以 mock 替代）。"""

from unittest import mock

from app.services.health import health_report_service as svc
from app.services.health import repository
from app.services.llm_client import LLMError
from tests.support import AssessmentTestCase

RULE_RESULT = {
    "diseaseId": "migraine",
    "status": "evaluated",
    "riskLevel": "moderate",
    "levelLabel": "中",
    "score": 6,
    "maxScore": 12,
    "hits": [
        {"ruleCode": "MIG-S2", "ruleName": "每月发作 1–2 次", "points": 1, "source": "演示规则"}
    ],
    "redFlags": [],
    "exclusions": [],
    "missingQuestions": [],
    "summary": "填写的信息中存在若干偏头痛相关特征，建议进一步就医评估。",
    "advice": "建议挂神经内科门诊。",
    "questionnaireVersion": "0.1.0-demo",
    "ruleVersion": "0.1.0-demo",
    "statusLabel": "演示规则（未经临床验证）",
    "sources": [{"name": "MedlinePlus 健康主题：Migraine", "url": "https://medlineplus.gov/migraine.html"}],
    "disclaimer": "筛查结果只表示是否建议进一步就医评估。",
}

EVIDENCE = {
    "graph": {
        "available": True,
        "facts": [{"fact": "偏头痛 —关联症状→ 头痛（症状）"}],
        "sources": [{"name": "MedlinePlus 健康主题：Migraine", "url": "https://medlineplus.gov/migraine.html"}],
    },
    "text": {
        "available": True,
        "insufficient": False,
        "evidence": [{"chunkId": "CH-0030", "title": "偏头痛：常见症状", "content": "…", "score": 0.82}],
        "sources": [{"name": "MedlinePlus 健康主题：Migraine", "url": "https://medlineplus.gov/migraine.html"}],
    },
    "coverage": {"graphCovered": True, "textCovered": True, "notes": []},
    "errors": [],
}

VALID_LLM = '{"interpretation": "解释文本", "knowledge": "知识文本", "suggestions": ["建议一", "建议二"]}'


class ReportServiceTest(AssessmentTestCase):
    def _prepare(self, rule_result=None, evidence=None, with_report=True) -> dict:
        record = repository.create_record(
            session_id="s" * 32,
            assessment_type="migraine",
            questionnaire_version="0.1.0-demo",
            rule_version="0.1.0-demo",
            graph_disease_id="DIS-008",
            age=34,
        )
        repository.save_symptoms(
            record["id"],
            [{"symptomName": "头痛", "graphEntityId": "SYM-018", "duration": "2 天",
              "extractionSource": "llm", "confirmed": True}],
        )
        repository.save_answers(record["id"], [{"questionId": "mig_freq", "value": "1-2"}])
        if with_report:
            rule = dict(rule_result or RULE_RESULT)
            repository.save_report(
                record["id"], rule.get("riskLevel") or "not_applicable", rule,
                evidence or EVIDENCE,
            )
        return record

    def test_sections_structure_and_risk_level_preserved(self):
        record = self._prepare()
        with mock.patch.object(svc.llm_client, "chat", return_value=VALID_LLM):
            data = svc.build(record)

        keys = [section["key"] for section in data["report"]["sections"]]
        self.assertEqual(
            keys,
            ["overview", "symptoms", "ruleResult", "interpretation", "knowledge",
             "sources", "advice", "visit", "disclaimer"],
        )
        self.assertEqual(data["rule"]["riskLevel"], "moderate")
        self.assertEqual(data["report"]["llmStatus"], "ok")

        stored = repository.get_report(record["id"])
        self.assertEqual(stored["riskLevel"], "moderate")
        self.assertEqual(stored["ruleResult"]["score"], 6)

        interpretation = next(
            section for section in data["report"]["sections"] if section["key"] == "interpretation"
        )
        self.assertEqual(interpretation["content"], "解释文本")
        self.assertTrue(interpretation["available"])

        rule_section = next(
            section for section in data["report"]["sections"] if section["key"] == "ruleResult"
        )
        self.assertIn("6/12", rule_section["content"])
        self.assertIn("模型输出不能修改此等级", rule_section["content"])

        sources = next(
            section for section in data["report"]["sections"] if section["key"] == "sources"
        )
        self.assertIn("MedlinePlus", sources["content"])

        advice = next(
            section for section in data["report"]["sections"] if section["key"] == "advice"
        )
        self.assertIn("建议一", advice["content"])

    def test_llm_invalid_json_marks_unavailable(self):
        record = self._prepare()
        with mock.patch.object(svc.llm_client, "chat", return_value="不是 JSON"):
            data = svc.build(record)

        self.assertEqual(data["report"]["llmStatus"], "unavailable")
        interpretation = next(
            section for section in data["report"]["sections"] if section["key"] == "interpretation"
        )
        self.assertFalse(interpretation["available"])
        self.assertIn("未能生成模型解释", interpretation["content"])
        self.assertEqual(data["rule"]["riskLevel"], "moderate")

        stored = repository.get_report(record["id"])
        self.assertEqual(stored["llmStatus"], "unavailable")
        self.assertTrue(stored["llmError"])

    def test_llm_error_marks_unavailable(self):
        record = self._prepare()
        with mock.patch.object(
            svc.llm_client, "chat", side_effect=LLMError("模型调用失败：超时")
        ):
            data = svc.build(record)
        self.assertEqual(data["report"]["llmStatus"], "unavailable")
        self.assertEqual(data["rule"]["riskLevel"], "moderate")

    def test_cached_report_avoids_second_llm_call(self):
        record = self._prepare()
        with mock.patch.object(svc.llm_client, "chat", return_value=VALID_LLM) as chat:
            svc.build(record)
            svc.build(record)
        self.assertEqual(chat.call_count, 1)

    def test_force_regenerates(self):
        record = self._prepare()
        with mock.patch.object(svc.llm_client, "chat", return_value=VALID_LLM) as chat:
            svc.build(record)
            svc.build(record, force=True)
        self.assertEqual(chat.call_count, 2)

    def test_not_applicable_skips_llm(self):
        rule = dict(RULE_RESULT)
        rule.update(
            status="not_applicable",
            riskLevel=None,
            levelLabel=None,
            score=None,
            hits=[],
            summary="演示版问卷仅覆盖 18–64 岁人群",
            advice="请直接咨询医生。",
        )
        record = self._prepare(rule_result=rule)
        with mock.patch.object(svc.llm_client, "chat", return_value=VALID_LLM) as chat:
            data = svc.build(record)

        self.assertEqual(chat.call_count, 0)
        visit = next(
            section for section in data["report"]["sections"] if section["key"] == "visit"
        )
        self.assertIn("不适用", visit["content"])

    def test_missing_report_raises(self):
        record = self._prepare(with_report=False)
        with self.assertRaises(svc.ReportError):
            svc.build(record)

    def test_missing_evidence_is_stated(self):
        evidence = {
            "graph": {"available": False, "facts": [], "sources": []},
            "text": {"available": False, "insufficient": True, "evidence": [], "sources": []},
            "coverage": {"graphCovered": False, "textCovered": False, "notes": []},
            "errors": [{"service": "neo4j", "message": "down"}],
        }
        record = self._prepare(evidence=evidence)
        with mock.patch.object(svc.llm_client, "chat", return_value=VALID_LLM):
            data = svc.build(record)

        sources = next(
            section for section in data["report"]["sections"] if section["key"] == "sources"
        )
        self.assertIn("未检索到可用", sources["content"])
        knowledge = next(
            section for section in data["report"]["sections"] if section["key"] == "knowledge"
        )
        self.assertEqual(knowledge["items"], [])

    def test_red_flag_wording(self):
        rule = dict(RULE_RESULT)
        rule.update(
            riskLevel="urgent",
            levelLabel="需立即就医",
            redFlags=[{
                "code": "SAFE-RF-SUDDEN",
                "description": "突然发生的最剧烈头痛",
                "advice": "请立即前往急诊。",
                "urgency": "emergency",
            }],
        )
        record = self._prepare(rule_result=rule)
        with mock.patch.object(svc.llm_client, "chat", return_value=VALID_LLM):
            data = svc.build(record)

        self.assertEqual(data["rule"]["riskLevel"], "urgent")
        visit = next(
            section for section in data["report"]["sections"] if section["key"] == "visit"
        )
        self.assertIn("急诊", visit["content"])
        rule_section = next(
            section for section in data["report"]["sections"] if section["key"] == "ruleResult"
        )
        self.assertIn("危险信号", rule_section["content"])
