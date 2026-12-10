"""健康评估接口（阶段1：项目列表、项目详情、匿名会话、模块自检）测试。"""

from app.config import Config
from tests.support import AssessmentTestCase


class HealthAssessmentApiTest(AssessmentTestCase):
    def test_list_diseases(self):
        payload = self.assert_success(self.client.get("/api/health-assessment/diseases"))
        data = payload["data"]
        self.assertEqual(data["total"], 3)
        self.assertEqual([d["id"] for d in data["diseases"]], ["migraine", "insomnia", "gerd"])
        self.assertIn("不是医学诊断", data["disclaimer"])
        for disease in data["diseases"]:
            self.assertIn("summary", disease)
            self.assertIn("instrument", disease)
            self.assertIn("audience", disease)
            self.assertTrue(disease["questionnaireReady"])
            self.assertGreater(disease["questionCount"], 0)

    def test_disease_detail(self):
        payload = self.assert_success(self.client.get("/api/health-assessment/diseases/migraine"))
        disease = payload["data"]["disease"]
        self.assertEqual(disease["id"], "migraine")
        self.assertEqual(disease["graph"]["diseaseId"], "DIS-008")
        self.assertTrue(disease["flow"])
        self.assertTrue(payload["data"]["disclaimer"])

    def test_disease_detail_insomnia_has_no_disease_node(self):
        payload = self.assert_success(self.client.get("/api/health-assessment/diseases/insomnia"))
        disease = payload["data"]["disease"]
        self.assertIsNone(disease["graph"]["diseaseId"])
        self.assertIn("SYM-070", disease["graph"]["anchorSymptomIds"])
        self.assertIn("没有「失眠」疾病节点", disease["graph"]["note"])

    def test_disease_detail_not_found(self):
        payload = self.assert_failure(
            self.client.get("/api/health-assessment/diseases/sleep_apnea"), "DISEASE_NOT_FOUND"
        )
        self.assertIn("sleep_apnea", payload["message"])

    def test_session_cookie_is_issued_once(self):
        first = self.client.get("/api/health-assessment/session")
        payload = self.assert_success(first)
        session_id = payload["data"]["sessionId"]
        self.assertEqual(len(session_id), 32)
        self.assertTrue(payload["data"]["isNew"])
        self.assertTrue(any(payload["data"]["limitations"]))

        cookie_header = first.headers.get("Set-Cookie", "")
        self.assertIn("ha_session=", cookie_header)
        self.assertIn("HttpOnly", cookie_header)

        # 同一客户端再次请求：沿用同一会话，不再新建
        second = self.assert_success(self.client.get("/api/health-assessment/session"))
        self.assertEqual(second["data"]["sessionId"], session_id)
        self.assertFalse(second["data"]["isNew"])

    def test_session_rejects_forged_cookie(self):
        self.client.set_cookie("ha_session", "not-a-valid-session")
        payload = self.assert_success(self.client.get("/api/health-assessment/session"))
        self.assertNotEqual(payload["data"]["sessionId"], "not-a-valid-session")
        self.assertTrue(payload["data"]["isNew"])

    # -- 问卷与记录创建（阶段2）-------------------------------------------

    def test_questionnaire(self):
        payload = self.assert_success(
            self.client.get("/api/health-assessment/questionnaires/migraine")
        )
        data = payload["data"]
        self.assertEqual(data["diseaseId"], "migraine")
        self.assertEqual(data["version"], "0.1.0-demo")
        self.assertGreaterEqual(data["visibleQuestions"], 10)
        self.assertLess(data["visibleQuestions"], data["totalQuestions"])
        # 全量题目（含条件题）必须下发，否则条件题永远无法被作答
        self.assertEqual(len(data["questions"]), data["totalQuestions"])
        self.assertIn("mig_duration", [question["id"] for question in data["questions"]])
        self.assertEqual(data["conditionalQuestions"], 2)
        self.assertTrue(data["levels"])
        for question in data["questions"]:
            self.assertIn("id", question)
            self.assertIn(question["type"], ("single", "multi", "scale", "number"))
            # 题目中不得出现任何计分信息
            self.assertNotIn("points", question)

    def test_questionnaire_unknown_disease(self):
        self.assert_failure(
            self.client.get("/api/health-assessment/questionnaires/unknown"), "DISEASE_NOT_FOUND"
        )

    def test_start_creates_record_and_session(self):
        response = self.client.post(
            "/api/health-assessment/start",
            json={"diseaseId": "migraine", "age": 32, "sex": "female", "duration": "2 周"},
        )
        payload = self.assert_success(response)
        record_id = payload["data"]["recordId"]
        self.assertTrue(record_id.startswith("HAR-"))
        self.assertEqual(payload["data"]["status"], "draft")
        self.assertEqual(payload["data"]["questionnaireVersion"], "0.1.0-demo")
        self.assertTrue(payload["data"]["sessionIsNew"])
        self.assertIn("ha_session=", response.headers.get("Set-Cookie", ""))

        # 记录已落库，且可通过会话查询
        from app.services.health import repository

        record = repository.get_record(record_id)
        self.assertEqual(record["assessmentType"], "migraine")
        self.assertEqual(record["graphDiseaseId"], "DIS-008")
        self.assertEqual(repository.count_records(payload["data"]["sessionId"]), 1)

    def test_start_rejects_invalid_params(self):
        self.assert_failure(self.client.post("/api/health-assessment/start", json={}), "INVALID_PARAMS")
        self.assert_failure(
            self.client.post("/api/health-assessment/start", json={"diseaseId": "migraine", "age": 0}),
            "INVALID_PARAMS",
        )
        self.assert_failure(
            self.client.post("/api/health-assessment/start", json={"diseaseId": "migraine", "age": "32"}),
            "INVALID_PARAMS",
        )
        self.assert_failure(
            self.client.post("/api/health-assessment/start", json={"diseaseId": "nope"}),
            "DISEASE_NOT_FOUND",
        )

    def test_module_health(self):
        payload = self.assert_success(self.client.get("/api/health-assessment/health"))
        data = payload["data"]
        self.assertTrue(data["enabled"])
        self.assertEqual(data["diseaseCount"], 3)
        self.assertEqual(data["dbSchemaVersion"], "1")
        self.assertEqual(
            sorted(data["questionnairesReady"]), ["gerd", "insomnia", "migraine"]
        )
        self.assertEqual(sorted(data["rulesReady"]), ["gerd", "insomnia", "migraine"])

    def test_disabled_switch(self):
        original = Config.ASSESSMENT_ENABLED
        Config.ASSESSMENT_ENABLED = False
        try:
            self.assert_failure(
                self.client.get("/api/health-assessment/diseases"), "ASSESSMENT_DISABLED"
            )
            self.assert_failure(
                self.client.get("/api/health-assessment/diseases/migraine"), "ASSESSMENT_DISABLED"
            )
            self.assert_failure(
                self.client.get("/api/health-assessment/session"), "ASSESSMENT_DISABLED"
            )
        finally:
            Config.ASSESSMENT_ENABLED = original

    # -- 回归：既有接口未受影响 -------------------------------------------

    def test_existing_health_endpoint_unchanged(self):
        payload = self.assert_success(self.client.get("/api/health"))
        self.assertEqual(payload["data"]["service"], "MedGraphRAG backend")
        self.assertEqual(payload["data"]["status"], "running")
        self.assertNotIn("llmApiKey", payload["data"])

    def test_existing_evaluation_summary_still_served(self):
        response = self.client.get("/api/evaluation/summary")
        payload = response.get_json()
        self.assertIn("success", payload)
        self.assertIn(payload["code"], ("SUCCESS", "NOT_IMPLEMENTED"))
