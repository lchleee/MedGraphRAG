"""问卷加载、条件显隐与答案校验测试。"""

import json
import tempfile
from pathlib import Path

from app.services.health import config_loader, questionnaire_service
from tests.support import AssessmentTestCase


class QuestionnaireTest(AssessmentTestCase):
    def setUp(self) -> None:
        super().setUp()
        questionnaire_service.reset_cache()

    def tearDown(self) -> None:
        questionnaire_service.reset_cache()
        super().tearDown()

    def test_all_questionnaires_load(self):
        for disease_id in ("migraine", "insomnia", "gerd"):
            payload = questionnaire_service.load(disease_id)
            self.assertEqual(payload["diseaseId"], disease_id)
            self.assertTrue(payload["version"])
            self.assertEqual(payload["status"], "demo")
            self.assertGreaterEqual(len(payload["questions"]), 8)

    def test_question_ids_unique_and_typed(self):
        for disease_id in ("migraine", "insomnia", "gerd"):
            questions = questionnaire_service.load(disease_id)["questions"]
            ids = [q["id"] for q in questions]
            self.assertEqual(len(ids), len(set(ids)))
            for question in questions:
                self.assertIn(question["type"], questionnaire_service.QUESTION_TYPES)

    def test_visible_questions_respect_show_if(self):
        # 未作答时，条件题不显示
        visible = [q["id"] for q in questionnaire_service.visible_questions("migraine", {})]
        self.assertNotIn("mig_duration", visible)
        self.assertNotIn("mig_triggers", visible)

        visible = [
            q["id"]
            for q in questionnaire_service.visible_questions("migraine", {"mig_freq": "1-2"})
        ]
        self.assertIn("mig_duration", visible)
        self.assertIn("mig_triggers", visible)

        # 明确"没有发作"时，条件题继续隐藏
        visible = [
            q["id"]
            for q in questionnaire_service.visible_questions("migraine", {"mig_freq": "none"})
        ]
        self.assertNotIn("mig_duration", visible)

    def test_validate_complete_answers(self):
        answers = self._migraine_answers()
        result = questionnaire_service.validate_answers("migraine", answers)
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["missing"], [])
        self.assertEqual(result["answers"]["mig_freq"], "1-2")

    def test_missing_required_answers(self):
        result = questionnaire_service.validate_answers("migraine", {"mig_age": "18-64"})
        self.assertEqual(result["errors"], [])
        self.assertIn("mig_freq", result["missing"])
        self.assertIn("mig_sudden", result["missing"])

    def test_invalid_option(self):
        answers = self._migraine_answers()
        answers["mig_nausea"] = "very_often"
        result = questionnaire_service.validate_answers("migraine", answers)
        self.assertTrue(result["errors"])
        self.assertEqual(result["errors"][0]["questionId"], "mig_nausea")

    def test_hidden_answer_is_ignored(self):
        answers = self._migraine_answers()
        answers["mig_freq"] = "none"
        answers["mig_duration"] = "4to72h"  # 条件不满足时不应计入
        result = questionnaire_service.validate_answers("migraine", answers)
        self.assertIn("mig_duration", result["ignored"])
        self.assertNotIn("mig_duration", result["answers"])

    def test_multi_answer_validation(self):
        answers = self._migraine_answers()
        answers["mig_triggers"] = ["stress", "sleep"]
        result = questionnaire_service.validate_answers("migraine", answers)
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["answers"]["mig_triggers"], ["stress", "sleep"])

        answers["mig_triggers"] = ["stress", "not_an_option"]
        result = questionnaire_service.validate_answers("migraine", answers)
        self.assertTrue(result["errors"])

    def test_scale_range(self):
        answers = self._insomnia_answers()
        answers["ins_onset"] = 5
        result = questionnaire_service.validate_answers("insomnia", answers)
        self.assertTrue(result["errors"])

        answers["ins_onset"] = 3
        result = questionnaire_service.validate_answers("insomnia", answers)
        self.assertEqual(result["errors"], [])

    def test_number_type_validation(self):
        question = {"id": "q_num", "type": "number", "min": 0, "max": 10}
        self.assertIsNone(questionnaire_service._validate_value(question, 5))
        self.assertIsNotNone(questionnaire_service._validate_value(question, 11))
        self.assertIsNotNone(questionnaire_service._validate_value(question, "5"))
        self.assertIsNotNone(questionnaire_service._validate_value(question, True))

    def test_unknown_disease_raises(self):
        with self.assertRaises(questionnaire_service.QuestionnaireError):
            questionnaire_service.load("no_such_disease")

    def test_bad_show_if_reference_rejected(self):
        original_dir = config_loader.QUESTIONNAIRE_DIR
        tmp_dir = Path(tempfile.mkdtemp(prefix="ha_q_"))
        try:
            bad = {
                "diseaseId": "migraine",
                "version": "x",
                "questions": [
                    {
                        "id": "q1",
                        "type": "single",
                        "required": True,
                        "title": "t",
                        "options": [{"value": "a", "label": "A"}],
                        "showIf": {"question": "not_defined", "op": "eq", "value": "a"},
                    }
                ],
            }
            (tmp_dir / "migraine.json").write_text(
                json.dumps(bad, ensure_ascii=False), encoding="utf-8"
            )
            config_loader.QUESTIONNAIRE_DIR = tmp_dir
            questionnaire_service.reset_cache()
            with self.assertRaises(questionnaire_service.QuestionnaireError):
                questionnaire_service.load("migraine")
        finally:
            config_loader.QUESTIONNAIRE_DIR = original_dir
            questionnaire_service.reset_cache()

    def test_public_view_delivers_all_questions_with_scoring_hidden(self):
        view = questionnaire_service.public_view("migraine")
        self.assertEqual(view["diseaseId"], "migraine")
        self.assertTrue(view["instrument"])
        self.assertFalse(view["instrument"]["licenseStatus"] == "verified")
        self.assertNotIn("scoring", json.dumps(view["questions"], ensure_ascii=False))

        # 条件题必须随全量题目一起下发，否则答题过程中永远无法出现
        ids = [question["id"] for question in view["questions"]]
        self.assertIn("mig_duration", ids)
        self.assertIn("mig_triggers", ids)
        self.assertEqual(len(ids), view["totalQuestions"])
        self.assertEqual(view["conditionalQuestions"], 2)
        self.assertLess(view["visibleQuestions"], view["totalQuestions"])

    def test_describe_and_format_missing(self):
        described = questionnaire_service.describe_questions(
            "insomnia", ["ins_notice", "unknown_q"]
        )
        self.assertEqual(described[0]["id"], "ins_notice")
        self.assertEqual(described[0]["number"], 12)
        self.assertIn("家人、同事或朋友", described[0]["title"])
        self.assertIsNone(described[1]["number"])

        message = questionnaire_service.format_missing("insomnia", ["ins_notice"])
        self.assertIn("还有 1 道必答题未完成", message)
        self.assertIn("第 12 题", message)
        self.assertNotIn("ins_notice", message)

    # -- 构造答案的辅助方法 -------------------------------------------------

    @staticmethod
    def _migraine_answers() -> dict:
        return {
            "mig_age": "18-64",
            "mig_trauma": "no",
            "mig_sudden": "no",
            "mig_neuro": "no",
            "mig_fever": "no",
            "mig_pregnant": "no",
            "mig_freq": "1-2",
            "mig_duration": "4to72h",
            "mig_nausea": "sometimes",
            "mig_light": "sometimes",
            "mig_disability": "sometimes",
            "mig_aura": "no",
            "mig_triggers": ["stress"],
        }

    @staticmethod
    def _insomnia_answers() -> dict:
        return {
            "ins_age": "adult",
            "ins_apnea": "no",
            "ins_acute": "no",
            "ins_mood": "no",
            "ins_pregnant": "no",
            "ins_onset": 2,
            "ins_maintain": 2,
            "ins_satisfaction": 2,
            "ins_interference": 2,
            "ins_worry": 2,
            "ins_daytime_mood": 2,
            "ins_notice": 2,
        }
