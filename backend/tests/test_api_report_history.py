"""报告与历史记录接口测试（阶段4）。"""

from unittest import mock

from app.services.health import repository
from tests.support import AssessmentTestCase

from tests.test_api_evaluate import KNOWLEDGE_FIXTURE
from tests.test_rule_engine import migraine_answers
from tests.test_report_service import VALID_LLM


class ReportHistoryApiTest(AssessmentTestCase):
    def _evaluate(self, answers=None, disease_id="migraine") -> str:
        started = self.assert_success(
            self.client.post(
                "/api/health-assessment/start",
                json={"diseaseId": disease_id, "age": 32, "duration": "2 周"},
            )
        )
        record_id = started["data"]["recordId"]
        with mock.patch(
            "app.api.health_assessment.health_knowledge_service.collect",
            return_value=KNOWLEDGE_FIXTURE,
        ):
            self.assert_success(
                self.client.post(
                    "/api/health-assessment/evaluate",
                    json={"recordId": record_id, "answers": answers or migraine_answers()},
                )
            )
        return record_id

    def test_report_generated_and_cached(self):
        record_id = self._evaluate()
        with mock.patch(
            "app.services.health.health_report_service.llm_client.chat",
            return_value=VALID_LLM,
        ) as chat:
            first = self.assert_success(
                self.client.get(f"/api/health-assessment/report/{record_id}")
            )
            second = self.assert_success(
                self.client.get(f"/api/health-assessment/report/{record_id}")
            )

        self.assertEqual(chat.call_count, 1)
        self.assertEqual(first["data"]["rule"]["riskLevel"], "moderate")
        self.assertEqual(second["data"]["rule"]["riskLevel"], "moderate")
        self.assertEqual(second["data"]["report"]["llmStatus"], "ok")
        self.assertEqual(len(first["data"]["report"]["sections"]), 9)

        # A–E 五类信息分区返回
        self.assertIn("symptoms", first["data"]["userInput"])
        self.assertIn("answers", first["data"])
        self.assertIn("facts", first["data"]["knowledge"]["graph"])
        self.assertIn("evidence", first["data"]["knowledge"]["text"])

    def test_report_requires_completed_evaluation(self):
        started = self.assert_success(
            self.client.post("/api/health-assessment/start", json={"diseaseId": "migraine"})
        )
        record_id = started["data"]["recordId"]
        self.assert_failure(
            self.client.get(f"/api/health-assessment/report/{record_id}"), "REPORT_NOT_READY"
        )

    def test_report_not_found(self):
        self.assert_failure(
            self.client.get("/api/health-assessment/report/HAR-unknown"), "RECORD_NOT_FOUND"
        )

    def test_report_forbidden_for_other_session(self):
        record_id = self._evaluate()
        other = self.app.test_client()
        self.assert_failure(
            other.get(f"/api/health-assessment/report/{record_id}"), "FORBIDDEN"
        )

    def test_history_lists_records(self):
        record_id = self._evaluate()
        payload = self.assert_success(self.client.get("/api/health-assessment/history"))
        data = payload["data"]
        self.assertEqual(data["total"], 1)
        self.assertEqual(data["records"][0]["recordId"], record_id)
        self.assertEqual(data["records"][0]["diseaseName"], "偏头痛相关症状筛查")
        self.assertEqual(data["records"][0]["riskLevel"], "moderate")
        self.assertTrue(data["limitations"])

    def test_history_empty_without_session(self):
        payload = self.assert_success(self.app.test_client().get("/api/health-assessment/history"))
        self.assertEqual(payload["data"]["records"], [])
        self.assertEqual(payload["data"]["total"], 0)

    def test_history_pagination_validation(self):
        self._evaluate()
        payload = self.assert_success(
            self.client.get("/api/health-assessment/history?limit=1&offset=0")
        )
        self.assertEqual(payload["data"]["limit"], 1)
        self.assert_failure(
            self.client.get("/api/health-assessment/history?limit=abc"), "INVALID_PARAMS"
        )

    def test_delete_record(self):
        record_id = self._evaluate()
        self.assert_success(self.client.delete(f"/api/health-assessment/history/{record_id}"))
        self.assertIsNone(repository.get_record(record_id))

        self.assert_failure(
            self.client.delete(f"/api/health-assessment/history/{record_id}"), "RECORD_NOT_FOUND"
        )
        payload = self.assert_success(self.client.get("/api/health-assessment/history"))
        self.assertEqual(payload["data"]["total"], 0)

    def test_delete_forbidden_for_other_session(self):
        record_id = self._evaluate()
        other = self.app.test_client()
        self.assert_failure(
            other.delete(f"/api/health-assessment/history/{record_id}"), "FORBIDDEN"
        )
        self.assertIsNotNone(repository.get_record(record_id))

    def test_extract_endpoint(self):
        with mock.patch(
            "app.services.health.symptom_extraction_service.llm_client.chat",
            return_value=(
                '{"symptoms": [{"name": "反酸", "duration": null, "frequency": "每天",'
                ' "severity": null}], "duration": null, "frequency": null, "severity": null}'
            ),
        ):
            payload = self.assert_success(
                self.client.post(
                    "/api/health-assessment/symptoms/extract",
                    json={"text": "最近每天吃完饭就反酸", "diseaseId": "gerd"},
                )
            )
        data = payload["data"]
        self.assertEqual(data["llmStatus"], "ok")
        self.assertEqual(data["symptoms"][0]["graphEntityId"], "SYM-025")
        self.assertFalse(data["symptoms"][0]["confirmed"])

    def test_extract_endpoint_validation(self):
        self.assert_failure(
            self.client.post("/api/health-assessment/symptoms/extract", json={"text": "  "}),
            "INVALID_PARAMS",
        )
        self.assert_failure(
            self.client.post(
                "/api/health-assessment/symptoms/extract",
                json={"text": "头痛", "diseaseId": "nope"},
            ),
            "DISEASE_NOT_FOUND",
        )
