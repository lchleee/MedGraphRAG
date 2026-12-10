"""症状抽取测试（模型以 mock 替代）。"""

from unittest import mock

from app.config import Config
from app.services.health import symptom_extraction_service as svc
from app.services.llm_client import LLMError
from tests.support import AssessmentTestCase

VALID_JSON = (
    '{"symptoms": [{"name": "头痛", "duration": "2 天", "frequency": "每天", "severity": "中度"},'
    ' {"name": "想吐", "duration": null, "frequency": null, "severity": null}],'
    ' "duration": "2 天", "frequency": null, "severity": null}'
)

FENCED_JSON = "```json\n" + VALID_JSON + "\n```"


class SymptomExtractionTest(AssessmentTestCase):
    def _extract(self, return_value=None, side_effect=None):
        with mock.patch.object(
            svc.llm_client, "chat",
            return_value=return_value, side_effect=side_effect,
        ) as chat:
            result = svc.extract("这两天一直头痛，还老想吐，晚上也睡不好")
        return result, chat

    def test_valid_json_is_mapped_to_entities(self):
        result, chat = self._extract(return_value=VALID_JSON)
        self.assertEqual(result["llmStatus"], "ok")
        self.assertEqual(result["source"], "llm")
        self.assertEqual(len(result["symptoms"]), 2)

        headache = result["symptoms"][0]
        self.assertEqual(headache["symptomName"], "头痛")
        self.assertEqual(headache["graphEntityId"], "SYM-018")
        self.assertEqual(headache["duration"], "2 天")
        #  AI 抽取结果不得直接视为用户已确认的症状
        self.assertFalse(headache["confirmed"])

        unmatched = result["symptoms"][1]
        self.assertIsNone(unmatched["graphEntityId"])
        self.assertIn("想吐", result["unmatched"])
        self.assertEqual(chat.call_count, 1)

    def test_code_fenced_json_accepted(self):
        result, _ = self._extract(return_value=FENCED_JSON)
        self.assertEqual(result["llmStatus"], "ok")
        self.assertEqual(len(result["symptoms"]), 2)

    def test_invalid_json_retries_once(self):
        result, chat = self._extract(side_effect=["这不是 JSON", VALID_JSON])
        self.assertEqual(result["llmStatus"], "ok")
        self.assertEqual(chat.call_count, 2)

    def test_invalid_twice_degrades_to_keyword(self):
        result, chat = self._extract(side_effect=["这不是 JSON", "仍然不是"])
        self.assertEqual(result["llmStatus"], "degraded")
        self.assertEqual(result["source"], "keyword")
        self.assertEqual(chat.call_count, 2)
        self.assertTrue(all(item["extractionSource"] == "keyword" for item in result["symptoms"]))
        self.assertTrue(any("手动核对" in note for note in result["notes"]))

    def test_llm_unavailable_degrades(self):
        result, chat = self._extract(side_effect=LLMError("模型调用失败：超时"))
        self.assertEqual(result["llmStatus"], "unavailable")
        self.assertEqual(result["source"], "keyword")
        # 关键词匹配仍能识别知识库内的已知症状
        names = {item["symptomName"] for item in result["symptoms"]}
        self.assertIn("头痛", names)
        self.assertTrue(any("模型服务不可用" in note for note in result["notes"]))

    def test_overlong_symptom_name_rejected(self):
        bad = '{"symptoms": [{"name": "这是一个特别特别特别特别长的症状名称超出了限制"}]}'
        result, chat = self._extract(side_effect=[bad, bad])
        self.assertEqual(result["llmStatus"], "degraded")
        self.assertEqual(chat.call_count, 2)

    def test_too_many_symptoms_rejected(self):
        items = ", ".join(f'{{"name": "症状{i}"}}' for i in range(20))
        bad = '{"symptoms": [' + items + "]}"
        result, _ = self._extract(side_effect=[bad, bad])
        self.assertEqual(result["llmStatus"], "degraded")

    def test_empty_text_raises(self):
        with self.assertRaises(svc.SymptomExtractionError):
            svc.extract("   ")

    def test_too_long_text_raises(self):
        original = Config.ASSESSMENT_MAX_TEXT_LENGTH
        Config.ASSESSMENT_MAX_TEXT_LENGTH = 10
        try:
            with self.assertRaises(svc.SymptomExtractionError):
                svc.extract("头痛" * 20)
        finally:
            Config.ASSESSMENT_MAX_TEXT_LENGTH = original
