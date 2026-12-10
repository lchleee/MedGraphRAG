"""实体识别抽取（entity_matcher）与 qa_service 封装的一致性回归测试。

冻结快照 ``fixtures/entity_match_snapshot.json`` 由抽取前的实现生成
（见 ``fixtures/_gen_entity_snapshot.py``），用于保证 GraphRAG 问答链路的
实体识别行为与改动前完全一致。
"""

import json
import unittest
from pathlib import Path

from app.services import entity_matcher, qa_service

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "entity_match_snapshot.json"


class EntityMatcherSnapshotTest(unittest.TestCase):
    def setUp(self) -> None:
        entity_matcher.reset_cache()
        self.snapshot = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def test_entity_matcher_matches_frozen_snapshot(self):
        cases = self.snapshot["test_set_questions"] + self.snapshot["extra_sentences"]
        self.assertGreaterEqual(len(cases), 55)
        for case in cases:
            with self.subTest(text=case["text"]):
                self.assertEqual(
                    entity_matcher.match_entities(case["text"]),
                    case["matched"],
                )

    def test_qa_service_wrapper_returns_same_result(self):
        cases = self.snapshot["test_set_questions"] + self.snapshot["extra_sentences"]
        for case in cases:
            with self.subTest(text=case["text"]):
                self.assertEqual(
                    qa_service._match_entities(case["text"]),
                    case["matched"],
                )

    def test_alias_index_size_unchanged(self):
        self.assertEqual(len(entity_matcher.load_alias_index()), 271)

    def test_empty_text_matches_nothing(self):
        self.assertEqual(entity_matcher.match_entities(""), [])
        self.assertEqual(entity_matcher.match_entities(None), [])
