"""评估接口（阶段3：POST /evaluate）测试。

知识检索以 mock 代替（真实检索已在 test_knowledge_service 与人工联调中验证），
重点验证：规则结果独立、答案不完整不产结果、会话归属校验、结果落库。
"""

from unittest import mock

from app.services.health import repository
from tests.support import AssessmentTestCase

from tests.test_rule_engine import migraine_answers

KNOWLEDGE_FIXTURE = {
    "graph": {
        "available": True,
        "disease": {"id": "DIS-008", "name_zh": "偏头痛"},
        "facts": [{"fact": "偏头痛 —关联症状→ 头痛（症状）"}],
        "relatedDiseases": [],
        "matchedSymptoms": [],
        "unmatchedSymptoms": [],
        "sources": [{"name": "MedlinePlus", "url": "https://medlineplus.gov/"}],
        "note": None,
    },
    "text": {
        "available": True,
        "insufficient": False,
        "query": "偏头痛",
        "evidence": [{"chunkId": "CH-0030", "content": "…", "score": 0.82}],
        "sources": [{"name": "MedlinePlus 健康主题：Migraine", "url": "https://medlineplus.gov/migraine.html"}],
        "threshold": 0.675,
    },
    "coverage": {"graphCovered": True, "textCovered": True, "notes": []},
    "errors": [],
    "retrievedAt": "2026-12-10T15:00:00",
}


class EvaluateApiTest(AssessmentTestCase):
    def _start(self, disease_id: str = "migraine") -> str:
        payload = self.assert_success(
            self.client.post(
                "/api/health-assessment/start",
                json={"diseaseId": disease_id, "age": 32, "duration": "2 周"},
            )
        )
        return payload["data"]["recordId"]

    def test_evaluate_success(self):
        record_id = self._start()
        with mock.patch(
            "app.api.health_assessment.health_knowledge_service.collect",
            return_value=KNOWLEDGE_FIXTURE,
        ):
            payload = self.assert_success(
                self.client.post(
                    "/api/health-assessment/evaluate",
                    json={"recordId": record_id, "answers": migraine_answers()},
                )
            )

        data = payload["data"]
        self.assertEqual(data["status"], "evaluated")
        self.assertEqual(data["riskLevel"], "moderate")
        self.assertEqual(data["rule"]["score"], 6)
        self.assertTrue(data["knowledgeAvailable"])
        self.assertEqual(data["next"], f"/health-assessment/report/{record_id}")

        # 落库：状态、答案、报告
        record = repository.get_record(record_id)
        self.assertEqual(record["status"], "evaluated")
        answers = repository.get_answers(record_id)
        self.assertEqual(answers["mig_freq"], "1-2")

        report = repository.get_report(record_id)
        self.assertEqual(report["riskLevel"], "moderate")
        self.assertEqual(report["ruleResult"]["score"], 6)
        self.assertEqual(report["llmStatus"], "pending")

    def test_evaluate_red_flag_sets_urgent(self):
        record_id = self._start()
        with mock.patch(
            "app.api.health_assessment.health_knowledge_service.collect",
            return_value=KNOWLEDGE_FIXTURE,
        ):
            payload = self.assert_success(
                self.client.post(
                    "/api/health-assessment/evaluate",
                    json={
                        "recordId": record_id,
                        "answers": migraine_answers(mig_sudden="yes"),
                    },
                )
            )
        self.assertEqual(payload["data"]["riskLevel"], "urgent")
        self.assertTrue(payload["data"]["rule"]["redFlags"])

    def test_evaluate_incomplete_answers(self):
        record_id = self._start()
        payload = self.assert_failure(
            self.client.post(
                "/api/health-assessment/evaluate",
                json={"recordId": record_id, "answers": {"mig_age": "18-64"}},
            ),
            "INVALID_ANSWERS",
        )
        # 提示必须是面向用户的「第 n 题 + 题干」，不能暴露内部题目 ID
        self.assertIn("道必答题未完成", payload["message"])
        self.assertIn("第", payload["message"])
        self.assertIn("「", payload["message"])
        self.assertNotIn("mig_freq", payload["message"])
        self.assertEqual(repository.get_report(record_id), None)

    def test_evaluate_invalid_answer_value(self):
        record_id = self._start()
        self.assert_failure(
            self.client.post(
                "/api/health-assessment/evaluate",
                json={"recordId": record_id, "answers": migraine_answers(mig_nausea="huge")},
            ),
            "RULE_ENGINE_ERROR",
        )

    def test_evaluate_record_not_found(self):
        self.assert_failure(
            self.client.post(
                "/api/health-assessment/evaluate",
                json={"recordId": "HAR-doesnotexist", "answers": migraine_answers()},
            ),
            "RECORD_NOT_FOUND",
        )

    def test_evaluate_requires_matching_session(self):
        record_id = self._start()
        other_client = self.app.test_client()
        self.assert_failure(
            other_client.post(
                "/api/health-assessment/evaluate",
                json={"recordId": record_id, "answers": migraine_answers()},
            ),
            "FORBIDDEN",
        )

    def test_evaluate_rejects_bad_symptoms(self):
        record_id = self._start()
        self.assert_failure(
            self.client.post(
                "/api/health-assessment/evaluate",
                json={
                    "recordId": record_id,
                    "answers": migraine_answers(),
                    "symptoms": [{"symptomName": "头痛", "graphEntityId": "BAD-1"}],
                },
            ),
            "INVALID_PARAMS",
        )

    def test_evaluate_persists_symptoms(self):
        record_id = self._start()
        with mock.patch(
            "app.api.health_assessment.health_knowledge_service.collect",
            return_value=KNOWLEDGE_FIXTURE,
        ):
            self.assert_success(
                self.client.post(
                    "/api/health-assessment/evaluate",
                    json={
                        "recordId": record_id,
                        "answers": migraine_answers(),
                        "symptoms": [
                            {
                                "symptomName": "头痛",
                                "graphEntityId": "SYM-018",
                                "duration": "2 天",
                                "frequency": "每天",
                                "severity": "中度",
                                "extractionSource": "llm",
                                "confirmed": True,
                            }
                        ],
                    },
                )
            )

        symptoms = repository.get_symptoms(record_id)
        self.assertEqual(len(symptoms), 1)
        self.assertEqual(symptoms[0]["graphEntityId"], "SYM-018")
        self.assertEqual(symptoms[0]["extractionSource"], "llm")
