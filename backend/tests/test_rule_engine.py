"""规则引擎测试（不依赖大语言模型、不依赖知识与数据库）。"""

from app.services.health import health_rule_engine as engine
from tests.support import AssessmentTestCase


def migraine_answers(**overrides) -> dict:
    answers = {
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
    }
    answers.update(overrides)
    return answers


def insomnia_answers(**overrides) -> dict:
    answers = {
        "ins_age": "adult",
        "ins_apnea": "no",
        "ins_acute": "no",
        "ins_mood": "no",
        "ins_pregnant": "no",
        "ins_onset": 0,
        "ins_maintain": 0,
        "ins_satisfaction": 0,
        "ins_interference": 0,
        "ins_worry": 0,
        "ins_daytime_mood": 0,
    }
    answers.update(overrides)
    return answers


def gerd_answers(**overrides) -> dict:
    answers = {
        "gerd_age": "adult",
        "gerd_bleed": "no",
        "gerd_dysphagia": "no",
        "gerd_weight": "no",
        "gerd_chest": "no",
        "gerd_heartburn": 0,
        "gerd_regurg": 0,
        "gerd_pain": 0,
        "gerd_nausea": 0,
        "gerd_sleep": 0,
    }
    answers.update(overrides)
    return answers


class RuleEngineTest(AssessmentTestCase):
    def setUp(self) -> None:
        super().setUp()
        engine.reset_cache()

    def tearDown(self) -> None:
        engine.reset_cache()
        super().tearDown()

    # -- 正常输入 ---------------------------------------------------------

    def test_low_risk(self):
        result = engine.evaluate(
            "migraine",
            migraine_answers(
                mig_freq="none", mig_nausea="never", mig_light="never", mig_disability="never"
            ),
        )
        # freq=none 时 duration 被隐藏，不参与计分
        self.assertEqual(result["status"], "evaluated")
        self.assertEqual(result["score"], 0)
        self.assertEqual(result["riskLevel"], "low")
        self.assertEqual(result["maxScore"], 12)
        self.assertEqual(result["redFlags"], [])

    def test_moderate_risk(self):
        result = engine.evaluate("migraine", migraine_answers())
        self.assertEqual(result["status"], "evaluated")
        self.assertEqual(result["score"], 6)
        self.assertEqual(result["riskLevel"], "moderate")

    def test_high_risk_with_multiple_hits(self):
        result = engine.evaluate(
            "migraine",
            migraine_answers(
                mig_freq="5plus",
                mig_nausea="often",
                mig_light="often",
                mig_disability="often",
                mig_aura="yes",
            ),
        )
        self.assertEqual(result["score"], 12)
        self.assertEqual(result["riskLevel"], "high")
        self.assertGreaterEqual(len(result["hits"]), 6)

    def test_insomnia_severe(self):
        result = engine.evaluate(
            "insomnia",
            insomnia_answers(
                ins_onset=4,
                ins_maintain=4,
                ins_satisfaction=4,
                ins_interference=4,
                ins_worry=4,
                ins_daytime_mood=4,
                ins_notice=4,
            ),
        )
        self.assertEqual(result["score"], 28)
        self.assertEqual(result["riskLevel"], "very_high")
        self.assertEqual(result["maxScore"], 28)

    def test_insomnia_hidden_question_not_scored(self):
        # ins_onset=0 时 ins_notice 隐藏，因此不计分
        result = engine.evaluate("insomnia", insomnia_answers(ins_satisfaction=3))
        self.assertEqual(result["score"], 3)
        self.assertEqual(result["riskLevel"], "low")

    def test_gerd_threshold_boundary(self):
        result = engine.evaluate(
            "gerd", gerd_answers(gerd_heartburn=2, gerd_regurg=2, gerd_sleep=2, gerd_med=2)
        )
        self.assertEqual(result["score"], 8)
        self.assertEqual(result["riskLevel"], "moderate")

        result = engine.evaluate(
            "gerd",
            gerd_answers(
                gerd_heartburn=3,
                gerd_regurg=3,
                gerd_pain=3,
                gerd_nausea=3,
                gerd_sleep=3,
                gerd_med=0,
            ),
        )
        self.assertEqual(result["score"], 15)
        self.assertEqual(result["riskLevel"], "high")

    # -- 危险信号 ---------------------------------------------------------

    def test_red_flag_short_circuits_to_urgent(self):
        result = engine.evaluate(
            "migraine", migraine_answers(mig_freq="none", mig_nausea="never", mig_sudden="yes")
        )
        self.assertEqual(result["status"], "evaluated")
        self.assertEqual(result["riskLevel"], "urgent")
        self.assertEqual(len(result["redFlags"]), 1)
        self.assertEqual(result["redFlags"][0]["code"], "SAFE-RF-SUDDEN")
        self.assertEqual(result["redFlags"][0]["urgency"], "emergency")
        self.assertIn("急诊", result["advice"])

    def test_red_flag_outranks_low_score(self):
        result = engine.evaluate("gerd", gerd_answers(gerd_bleed="yes"))
        self.assertEqual(result["score"], 0)
        self.assertEqual(result["riskLevel"], "urgent")

    def test_urgent_flag_bumps_level_to_high(self):
        result = engine.evaluate("gerd", gerd_answers(gerd_weight="yes"))
        self.assertEqual(result["riskLevel"], "high")
        self.assertEqual(result["redFlags"][0]["urgency"], "urgent")

    # -- 输入不完整 / 不适用 ----------------------------------------------

    def test_incomplete_answers(self):
        result = engine.evaluate("migraine", {"mig_age": "18-64", "mig_freq": "1-2"})
        self.assertEqual(result["status"], "incomplete")
        self.assertIsNone(result["riskLevel"])
        self.assertIsNone(result["score"])
        self.assertIn("mig_sudden", result["missingQuestions"])

    def test_not_applicable_by_age(self):
        result = engine.evaluate("migraine", migraine_answers(mig_age="lt18"))
        self.assertEqual(result["status"], "not_applicable")
        self.assertIsNone(result["riskLevel"])
        self.assertEqual(result["exclusions"][0]["code"], "MIG-EX-AGE")
        self.assertIn("18–64", result["advice"])

    def test_not_applicable_takes_precedence_over_red_flag(self):
        result = engine.evaluate("migraine", migraine_answers(mig_age="gt65", mig_sudden="yes"))
        self.assertEqual(result["status"], "not_applicable")

    def test_invalid_answer_raises(self):
        with self.assertRaises(engine.RuleEngineError):
            engine.evaluate("migraine", migraine_answers(mig_nausea="very_often"))

    # -- 配置异常与版本 ---------------------------------------------------

    def test_missing_rule_config_raises(self):
        with self.assertRaises(engine.RuleEngineError):
            engine.load_rules("no_such_disease")

    def test_result_carries_versions(self):
        result = engine.evaluate("gerd", gerd_answers())
        self.assertEqual(result["ruleVersion"], "0.1.0-demo")
        self.assertEqual(result["questionnaireVersion"], "0.1.0-demo")
        self.assertEqual(result["configStatus"], "demo")
        self.assertTrue(result["disclaimer"])
        self.assertTrue(result["sources"])

    def test_levels_cover_full_range(self):
        for disease_id in ("migraine", "insomnia", "gerd"):
            rules = engine.load_rules(disease_id)
            levels = sorted(rules["levels"], key=lambda item: item["min"])
            self.assertEqual(levels[0]["min"], 0)
            self.assertEqual(levels[-1]["max"], rules["maxScore"])
            for index in range(len(levels) - 1):
                self.assertEqual(levels[index]["max"] + 1, levels[index + 1]["min"])

    def test_engine_has_no_llm_dependency(self):
        """规则引擎不得导入大模型或检索服务（结果必须独立于 LLM）。"""
        import inspect

        source = inspect.getsource(engine)
        for forbidden in ("llm_client", "retrieval_service", "graph_service"):
            self.assertNotIn(forbidden, source)
