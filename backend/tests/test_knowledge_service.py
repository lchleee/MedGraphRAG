"""健康评估的医学证据检索测试（图谱/文本服务均以 mock 替代，不依赖运行环境）。"""

from unittest import mock

from app.services.graph_service import GraphServiceError
from app.services.health import health_knowledge_service as svc
from app.services.retrieval_service import RetrievalServiceError
from tests.support import AssessmentTestCase


def node(entity_id: str, node_type: str, name: str, source: str = "MedlinePlus") -> dict:
    return {
        "id": entity_id,
        "type": node_type,
        "name_zh": name,
        "name_en": name,
        "desc": None,
        "source_name": source,
        "source_url": "https://medlineplus.gov/",
    }


def neighbor(entity: dict, rel_type: str, direction: str = "outgoing") -> dict:
    return {"node": entity, "relType": rel_type, "direction": direction}


def text_item(chunk_id: str, score: float, title: str = "偏头痛：常见症状") -> dict:
    return {
        "chunk_id": chunk_id,
        "content": "偏头痛常见症状包括头痛、恶心、呕吐、畏光。",
        "score": score,
        "title": title,
        "document_id": "DIS-008",
        "source_name": "MedlinePlus 健康主题：Migraine",
        "source_url": "https://medlineplus.gov/migraine.html",
    }


MIGRAINE_NEIGHBORS = {
    "source": node("DIS-008", "Disease", "偏头痛"),
    "neighbors": [
        neighbor(node("SYM-018", "Symptom", "头痛"), "HAS_SYMPTOM"),
        neighbor(node("SYM-019", "Symptom", "畏光"), "HAS_SYMPTOM"),
        neighbor(node("EXM-032", "Examination", "头颅CT检查"), "REQUIRES_TEST"),
        neighbor(node("DRG-002", "Drug", "布洛芬"), "INDICATED_FOR", direction="incoming"),
    ],
}

SYMPTOM_NEIGHBORS = {
    "source": node("SYM-070", "Symptom", "失眠"),
    "neighbors": [
        neighbor(node("DIS-039", "Disease", "抑郁症"), "HAS_SYMPTOM", direction="incoming"),
        neighbor(node("DIS-040", "Disease", "广泛性焦虑障碍"), "HAS_SYMPTOM", direction="incoming"),
    ],
}

HEADACHE_NEIGHBORS = {
    "source": node("SYM-018", "Symptom", "头痛"),
    "neighbors": [
        neighbor(node("DIS-008", "Disease", "偏头痛"), "HAS_SYMPTOM", direction="incoming"),
        neighbor(node("DIS-001", "Disease", "高血压"), "HAS_SYMPTOM", direction="incoming"),
    ],
}


class KnowledgeServiceTest(AssessmentTestCase):
    def _patch_graph(self, mapping: dict):
        def neighbors(node_id, limit=50):
            return mapping.get(node_id)

        return mock.patch.multiple(
            "app.services.graph_service.GraphService",
            neighbors=mock.MagicMock(side_effect=neighbors),
            node_detail=mock.MagicMock(side_effect=lambda node_id: node(node_id, "Disease", "偏头痛")),
        )

    def test_graph_facts_and_text_evidence(self):
        with self._patch_graph({"DIS-008": MIGRAINE_NEIGHBORS}), mock.patch.object(
            svc.retrieval_service, "search", return_value=[text_item("CH-0030", 0.82)]
        ):
            result = svc.collect("migraine", symptoms=[{"symptomName": "头痛"}])

        facts = [item["fact"] for item in result["graph"]["facts"]]
        self.assertIn("偏头痛 —关联症状→ 头痛（症状）", facts)
        self.assertIn("偏头痛 —相关检查→ 头颅CT检查（检查）", facts)
        self.assertIn("布洛芬（药品） —适应证→ 偏头痛", facts)
        self.assertTrue(result["graph"]["available"])
        self.assertEqual(len(result["text"]["evidence"]), 1)
        self.assertFalse(result["text"]["insufficient"])
        self.assertTrue(result["coverage"]["graphCovered"])
        self.assertTrue(result["coverage"]["textCovered"])
        self.assertTrue(result["text"]["sources"])
        self.assertEqual(result["errors"], [])

    def test_symptom_reverse_lookup_produces_related_diseases(self):
        with self._patch_graph(
            {"DIS-008": MIGRAINE_NEIGHBORS, "SYM-018": HEADACHE_NEIGHBORS}
        ), mock.patch.object(
            svc.retrieval_service, "search", return_value=[text_item("CH-0030", 0.82)]
        ):
            result = svc.collect(
                "migraine",
                symptoms=[{"symptomName": "头痛", "graphEntityId": "SYM-018"}],
            )

        related = {item["name"] for item in result["graph"]["relatedDiseases"]}
        self.assertEqual(related, {"偏头痛", "高血压"})
        self.assertTrue(
            any("不代表用户患有" in note for note in result["coverage"]["notes"])
        )
        # 反查同样产出可读的结构化事实
        facts = [item["fact"] for item in result["graph"]["facts"]]
        self.assertIn("高血压（疾病） —关联症状→ 头痛", facts)

    def test_graph_unavailable_is_reported_not_fabricated(self):
        with mock.patch.object(
            svc.graph_service.GraphService,
            "node_detail",
            side_effect=GraphServiceError("connection refused"),
        ), mock.patch.object(
            svc.retrieval_service, "search", return_value=[text_item("CH-0030", 0.9)]
        ):
            result = svc.collect("migraine", symptoms=[])

        self.assertFalse(result["graph"]["available"])
        self.assertEqual(result["graph"]["facts"], [])
        self.assertEqual(result["errors"][0]["service"], "neo4j")
        self.assertTrue(any("图谱" in note for note in result["coverage"]["notes"]))
        # 文本证据仍然可用
        self.assertTrue(result["text"]["available"])

    def test_text_unavailable_is_reported(self):
        with self._patch_graph({"DIS-008": MIGRAINE_NEIGHBORS}), mock.patch.object(
            svc.retrieval_service,
            "search",
            side_effect=RetrievalServiceError("collection missing"),
        ):
            result = svc.collect("migraine", symptoms=[])

        self.assertFalse(result["text"]["available"])
        self.assertTrue(result["text"]["insufficient"])
        self.assertEqual(result["text"]["evidence"], [])
        self.assertEqual(result["errors"][0]["service"], "chromadb")
        self.assertFalse(result["coverage"]["textCovered"])

    def test_low_score_text_marked_insufficient(self):
        with self._patch_graph({"DIS-008": MIGRAINE_NEIGHBORS}), mock.patch.object(
            svc.retrieval_service, "search", return_value=[text_item("CH-0100", 0.41)]
        ):
            result = svc.collect("migraine", symptoms=[])

        self.assertTrue(result["text"]["insufficient"])
        self.assertEqual(len(result["text"]["evidence"]), 1)  # 保留最接近的一条并标注不足
        self.assertFalse(result["coverage"]["textCovered"])

    def test_insomnia_without_disease_node(self):
        with mock.patch.object(
            svc.graph_service.GraphService,
            "neighbors",
            side_effect=lambda node_id, limit=50: SYMPTOM_NEIGHBORS,
        ), mock.patch.object(
            svc.retrieval_service, "search", return_value=[text_item("CH-0154", 0.7, "抑郁症：常见症状")]
        ):
            result = svc.collect("insomnia", symptoms=[{"symptomName": "失眠"}])

        self.assertIsNone(result["graph"]["disease"])
        self.assertTrue(
            any("没有「失眠」疾病节点" in (note or "") for note in result["coverage"]["notes"])
        )
        self.assertEqual(result["graph"]["relatedDiseases"][0]["viaSymptom"], "失眠")

    def test_unmatched_symptom_kept_as_text(self):
        with self._patch_graph({"DIS-008": MIGRAINE_NEIGHBORS}), mock.patch.object(
            svc.retrieval_service, "search", return_value=[text_item("CH-0030", 0.82)]
        ):
            result = svc.collect(
                "migraine", symptoms=[{"symptomName": "说不上来的头部压迫感"}]
            )

        self.assertEqual(len(result["graph"]["unmatchedSymptoms"]), 1)
        self.assertIn("说不上来的头部压迫感", result["graph"]["unmatchedSymptoms"][0])

    def test_unknown_disease_raises(self):
        with self.assertRaises(ValueError):
            svc.collect("no_such_disease")
