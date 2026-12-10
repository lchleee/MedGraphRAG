"""评估项目配置的加载与校验测试。"""

import json
import tempfile
from pathlib import Path

from app.services.health import config_loader
from tests.support import AssessmentTestCase

BACKEND_DIR = Path(__file__).resolve().parents[1]
ENTITIES_FILE = BACKEND_DIR.parent / "data" / "imported" / "entities.json"


class ConfigLoaderTest(AssessmentTestCase):
    def test_loads_three_projects(self):
        payload = config_loader.load_diseases()
        ids = [p["id"] for p in payload["projects"]]
        self.assertEqual(ids, ["migraine", "insomnia", "gerd"])
        self.assertTrue(payload["schemaVersion"])
        self.assertTrue(payload["disclaimer"])

    def test_every_project_declares_versions_and_status(self):
        for project in config_loader.list_projects():
            self.assertEqual(project["status"], "demo")
            self.assertTrue(project["questionnaireVersion"])
            self.assertTrue(project["ruleVersion"])
            self.assertTrue(project["instrument"]["licenseStatus"])
            self.assertTrue(project["audience"]["applicable"])
            self.assertTrue(project["audience"]["notApplicable"])
            self.assertTrue(project["redFlags"])
            for source in project["sources"]:
                self.assertTrue(source["name"])
                self.assertTrue(source["url"].startswith("http"))

    def test_graph_mapping(self):
        migraine = config_loader.get_project("migraine")
        gerd = config_loader.get_project("gerd")
        insomnia = config_loader.get_project("insomnia")

        self.assertEqual(migraine["graph"]["diseaseId"], "DIS-008")
        self.assertEqual(gerd["graph"]["diseaseId"], "DIS-021")
        # 现有图谱没有失眠疾病节点，配置必须如实体现，而不是编造 ID
        self.assertIsNone(insomnia["graph"]["diseaseId"])
        self.assertIn("SYM-070", insomnia["graph"]["anchorSymptomIds"])

    def test_graph_ids_exist_in_knowledge_base(self):
        """配置中引用的实体 ID 必须真实存在于项目知识库。"""
        entities = json.loads(ENTITIES_FILE.read_text(encoding="utf-8"))
        known = {e["id"]: e["type"] for e in entities}

        for project in config_loader.list_projects():
            disease_id = project["graph"]["diseaseId"]
            if disease_id:
                self.assertIn(disease_id, known)
                self.assertEqual(known[disease_id], "Disease")
            for symptom_id in project["graph"]["anchorSymptomIds"]:
                self.assertIn(symptom_id, known)
                self.assertEqual(known[symptom_id], "Symptom")

    def test_unknown_project_returns_none(self):
        self.assertIsNone(config_loader.get_project("no_such_project"))
        self.assertIsNone(config_loader.get_project(""))

    def test_questionnaire_ready(self):
        """阶段2 起问卷与规则已落地，状态字段必须如实反映文件存在性。"""
        migraine = config_loader.get_project("migraine")
        self.assertTrue(migraine["questionnaireReady"])
        self.assertTrue(migraine["rulesReady"])
        self.assertGreater(migraine["questionCount"], 0)
        self.assertEqual(migraine["conditionalQuestionCount"], 2)
        self.assertEqual(config_loader.get_project("gerd")["conditionalQuestionCount"], 1)

    def test_invalid_config_raises(self):
        original = config_loader.DISEASES_FILE
        tmp = tempfile.NamedTemporaryFile(
            "w", suffix=".json", delete=False, encoding="utf-8"
        )
        try:
            json.dump(
                {"schemaVersion": "x", "disclaimer": "d", "projects": [{"id": "broken"}]},
                tmp,
                ensure_ascii=False,
            )
            tmp.close()
            config_loader.DISEASES_FILE = Path(tmp.name)
            config_loader.reset_cache()
            with self.assertRaises(config_loader.ConfigError):
                config_loader.load_diseases(force=True)
        finally:
            config_loader.DISEASES_FILE = original
            config_loader.reset_cache()
            Path(tmp.name).unlink(missing_ok=True)

    def test_duplicate_project_id_raises(self):
        original = config_loader.DISEASES_FILE
        payload = json.loads(original.read_text(encoding="utf-8"))
        payload["projects"].append(payload["projects"][0])
        tmp = tempfile.NamedTemporaryFile(
            "w", suffix=".json", delete=False, encoding="utf-8"
        )
        try:
            json.dump(payload, tmp, ensure_ascii=False)
            tmp.close()
            config_loader.DISEASES_FILE = Path(tmp.name)
            config_loader.reset_cache()
            with self.assertRaises(config_loader.ConfigError):
                config_loader.load_diseases(force=True)
        finally:
            config_loader.DISEASES_FILE = original
            config_loader.reset_cache()
            Path(tmp.name).unlink(missing_ok=True)
