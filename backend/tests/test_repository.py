"""评估记录持久化（SQLite）测试。"""

import sqlite3

from app.services.health import repository
from tests.support import AssessmentTestCase


class RepositoryTest(AssessmentTestCase):
    def _create(self, session_id: str = "s" * 32, **kwargs) -> dict:
        return repository.create_record(
            session_id=session_id,
            assessment_type=kwargs.pop("assessment_type", "migraine"),
            questionnaire_version="0.1.0-demo",
            rule_version="0.1.0-demo",
            graph_disease_id=kwargs.pop("graph_disease_id", "DIS-008"),
            **kwargs,
        )

    def test_schema_created(self):
        repository.init_db()
        self.assertEqual(repository.schema_version(), repository.SCHEMA_VERSION)

        conn = sqlite3.connect(str(repository.db_path()))
        try:
            names = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            }
        finally:
            conn.close()
        for table in (
            "health_assessment_records",
            "health_assessment_symptoms",
            "health_assessment_answers",
            "health_assessment_reports",
            "health_assessment_rules",
            "health_assessment_meta",
        ):
            self.assertIn(table, names)

    def test_create_and_get_record(self):
        record = self._create(age=32, sex="female", duration="3 个月")
        self.assertTrue(record["id"].startswith("HAR-"))
        self.assertEqual(record["status"], "draft")
        self.assertEqual(record["graphDiseaseId"], "DIS-008")
        self.assertEqual(record["age"], 32)

        fetched = repository.get_record(record["id"])
        self.assertEqual(fetched["id"], record["id"])

    def test_record_is_scoped_by_session(self):
        session_a, session_b = "a" * 32, "b" * 32
        repo_a = self._create(session_id=session_a)
        self._create(session_id=session_b)

        self.assertEqual(repository.count_records(session_a), 1)
        self.assertEqual(repository.count_records(session_b), 1)

        listed = repository.list_records(session_a)
        self.assertEqual([r["id"] for r in listed], [repo_a["id"]])

        # 其他会话不能删除
        self.assertFalse(repository.delete_record(repo_a["id"], session_b))
        self.assertIsNotNone(repository.get_record(repo_a["id"]))

        self.assertTrue(repository.delete_record(repo_a["id"], session_a))
        self.assertIsNone(repository.get_record(repo_a["id"]))

    def test_update_record_whitelist(self):
        record = self._create()
        updated = repository.update_record(record["id"], status="evaluated", age=41)
        self.assertEqual(updated["status"], "evaluated")
        self.assertEqual(updated["age"], 41)

        with self.assertRaises(repository.RepositoryError):
            repository.update_record(record["id"], session_id="hijack")

    def test_invalid_status_rejected(self):
        with self.assertRaises(repository.RepositoryError):
            self._create(status="weird")

    def test_answers_upsert(self):
        record = self._create()
        repository.save_answers(
            record["id"],
            [
                {"questionId": "mig_q1", "value": "often"},
                {"questionId": "mig_q2", "value": 2},
            ],
        )
        repository.save_answers(record["id"], [{"questionId": "mig_q1", "value": "rare"}])

        answers = repository.get_answers(record["id"])
        self.assertEqual(answers, {"mig_q1": "rare", "mig_q2": 2})

    def test_symptoms_replaced_and_roundtrip(self):
        record = self._create()
        repository.save_symptoms(
            record["id"],
            [
                {
                    "symptomName": "头痛",
                    "graphEntityId": "SYM-018",
                    "duration": "2 天",
                    "frequency": "每天",
                    "severity": "中度",
                    "extractionSource": "llm",
                    "confirmed": True,
                    "rawText": "这两天一直头痛",
                }
            ],
        )
        repository.save_symptoms(
            record["id"],
            [
                {
                    "symptomName": "头痛",
                    "graphEntityId": "SYM-018",
                    "extractionSource": "manual",
                    "confirmed": True,
                },
                {
                    "symptomName": "说不清的感觉",
                    "graphEntityId": None,
                    "extractionSource": "llm",
                    "confirmed": False,
                },
            ],
        )

        symptoms = repository.get_symptoms(record["id"])
        self.assertEqual(len(symptoms), 2)
        self.assertEqual(symptoms[0]["extractionSource"], "manual")
        self.assertIsNone(symptoms[1]["graphEntityId"])
        self.assertFalse(symptoms[1]["confirmed"])

    def test_report_keeps_rule_result_isolated(self):
        record = self._create()
        rule_result = {
            "riskLevel": "moderate",
            "score": 3,
            "redFlags": [],
            "hits": [{"ruleCode": "MIG-S1", "points": 3}],
            "ruleVersion": "0.1.0-demo",
        }
        evidence = {"graph": [{"fact": "偏头痛 —关联症状→ 头痛"}], "text": []}

        repository.save_report(record["id"], "moderate", rule_result, evidence)
        report = repository.get_report(record["id"])
        self.assertEqual(report["riskLevel"], "moderate")
        self.assertEqual(report["llmStatus"], "pending")
        self.assertEqual(report["ruleResult"]["hits"][0]["ruleCode"], "MIG-S1")

        # LLM 解释写回，不得改变风险等级与规则结果
        repository.update_report_content(
            record["id"], {"sections": [{"title": "本次评估概况", "body": "…"}]}, "ok"
        )
        report = repository.get_report(record["id"])
        self.assertEqual(report["riskLevel"], "moderate")
        self.assertEqual(report["ruleResult"]["score"], 3)
        self.assertEqual(report["llmStatus"], "ok")
        self.assertEqual(report["reportContent"]["sections"][0]["title"], "本次评估概况")

    def test_rules_snapshot(self):
        written = repository.sync_rules(
            "migraine",
            [
                {
                    "code": "MIG-S1",
                    "description": "存在畏光时加分",
                    "expression": {"all": [{"question": "mig_q_light", "op": "eq", "value": 1}]},
                    "source": "演示规则",
                    "enabled": True,
                }
            ],
            "0.1.0-demo",
        )
        self.assertEqual(written, 1)

        rules = repository.get_rules("migraine")
        self.assertEqual(len(rules), 1)
        self.assertEqual(rules[0]["code"], "MIG-S1")
        self.assertTrue(rules[0]["enabled"])
        self.assertEqual(rules[0]["expression"]["all"][0]["question"], "mig_q_light")

        self.assertEqual(repository.get_rules("migraine", "9.9.9"), [])
