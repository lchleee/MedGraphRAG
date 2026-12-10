"""句子级证据对齐的单元测试（不依赖网络与模型）。"""

import unittest

from app.services import citation_service as cs


class TestSplitSentences(unittest.TestCase):
    def test_removes_inline_citation_line(self):
        answer = "高血压常见症状为头痛、头晕。依据：证据1、证据2"
        self.assertEqual(cs.split_sentences(answer), ["高血压常见症状为头痛、头晕。"])

    def test_splits_on_sentence_endings(self):
        self.assertEqual(
            cs.split_sentences("第一句。第二句！第三句？"),
            ["第一句。", "第二句！", "第三句？"],
        )

    def test_bullet_items_become_separate_sentences(self):
        answer = "可能并发症包括：\n- 冠心病（图谱2）\n- 脑卒中（图谱3）\n"
        sentences = cs.split_sentences(answer)
        self.assertEqual(len(sentences), 2)
        self.assertTrue(sentences[0].startswith("冠心病"))
        self.assertTrue(sentences[1].startswith("脑卒中"))

    def test_lead_in_colon_sentence_is_dropped(self):
        self.assertEqual(cs.split_sentences("可能并发症包括：\n- 冠心病。"), ["冠心病。"])

    def test_ignores_blank_and_symbol_only(self):
        self.assertEqual(cs.split_sentences("\n\n。。\n"), [])


class TestInlineIds(unittest.TestCase):
    def test_extracts_chinese_parens(self):
        self.assertEqual(
            cs.extract_inline_ids("冠心病（图谱2、图谱5）和脑卒中（图谱3）。"),
            ["图谱2", "图谱5", "图谱3"],
        )

    def test_extracts_ascii_parens(self):
        self.assertEqual(cs.extract_inline_ids("见表 (证据1, 证据3)。"), ["证据1", "证据3"])

    def test_ignores_parens_without_ids(self):
        self.assertEqual(cs.extract_inline_ids("知识图谱提示（可能并发症关系）。"), [])

    def test_dedupes(self):
        self.assertEqual(cs.extract_inline_ids("头痛（图谱1）与头晕（图谱1）。"), ["图谱1"])


class TestAlign(unittest.TestCase):
    evidence = [
        {"evidence_id": "证据1", "content": "高血压较常出现的症状包括：头痛、头晕、耳鸣、心悸、视力模糊。"},
        {"evidence_id": "图谱1", "content": "高血压 —关联症状→ 头痛（症状）"},
    ]

    def test_inline_citation_is_explicit(self):
        answer = "高血压可能出现头痛（图谱1）。"
        aligned = cs.align(answer, self.evidence)
        self.assertEqual(aligned[0]["status"], "explicit")
        self.assertEqual(aligned[0]["evidence_ids"], ["图谱1"])
        self.assertEqual(aligned[0]["invalid_ids"], [])

    def test_unknown_id_is_flagged(self):
        answer = "高血压可能出现头痛（图谱9）。"
        aligned = cs.align(answer, self.evidence)
        self.assertEqual(aligned[0]["status"], "none")
        self.assertEqual(aligned[0]["invalid_ids"], ["图谱9"])

    def test_copied_sentence_is_inferred(self):
        answer = "高血压较常出现的症状包括头痛、头晕、耳鸣、心悸和视力模糊。"
        aligned = cs.align(answer, self.evidence)
        self.assertEqual(aligned[0]["status"], "inferred")
        self.assertEqual(aligned[0]["evidence_ids"], ["证据1"])

    def test_unrelated_sentence_is_none(self):
        aligned = cs.align("建议您保持规律作息并适当运动。", self.evidence)
        self.assertEqual(aligned[0]["status"], "none")

    def test_empty_evidence_marks_none(self):
        aligned = cs.align("任意回答内容。", [])
        self.assertEqual(aligned[0]["status"], "none")

    def test_short_transition_sentence_skipped(self):
        aligned = cs.align("总之。", self.evidence)
        self.assertEqual(aligned[0]["status"], "none")


class TestRates(unittest.TestCase):
    sentences = [
        {"status": "explicit", "evidence_ids": ["图谱1"], "invalid_ids": []},
        {"status": "inferred", "evidence_ids": ["证据1"], "invalid_ids": []},
        {"status": "partial", "evidence_ids": ["证据2"], "invalid_ids": []},
        {"status": "none", "evidence_ids": [], "invalid_ids": ["图谱9"]},
    ]

    def test_support_rate_counts_explicit_and_inferred(self):
        self.assertEqual(cs.support_rate(self.sentences), 0.5)

    def test_coverage_rate_includes_partial(self):
        self.assertEqual(cs.coverage_rate(self.sentences), 0.75)

    def test_citation_validity(self):
        """只统计模型自报的编号：1 条有效 + 1 条无效 = 2，其中 1 条无效。"""
        total, invalid = cs.citation_validity(self.sentences)
        self.assertEqual(total, 2)
        self.assertEqual(invalid, 1)

    def test_empty(self):
        self.assertEqual(cs.support_rate([]), 0.0)
        self.assertEqual(cs.coverage_rate([]), 0.0)


if __name__ == "__main__":
    unittest.main()
