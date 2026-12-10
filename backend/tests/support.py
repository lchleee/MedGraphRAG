"""测试公共夹具：每个用例使用独立的临时 SQLite 文件与 Flask 测试客户端。"""

import tempfile
import unittest
from pathlib import Path

from app import create_app
from app.config import Config
from app.services.health import config_loader, repository


class AssessmentTestCase(unittest.TestCase):
    """隔离数据库的测试基类。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="ha_test_")
        self._saved_db_path = Config.ASSESSMENT_DB_PATH
        Config.ASSESSMENT_DB_PATH = str(Path(self._tmp.name) / "health_assessment.db")
        repository.reset_schema_cache()
        config_loader.reset_cache()
        self.app = create_app()
        self.app.config.update(TESTING=True)
        self.client = self.app.test_client()

    def tearDown(self) -> None:
        Config.ASSESSMENT_DB_PATH = self._saved_db_path
        repository.reset_schema_cache()
        config_loader.reset_cache()
        self._tmp.cleanup()

    # -- 便捷断言 ---------------------------------------------------------

    def assert_envelope(self, payload: dict) -> None:
        self.assertEqual(
            set(payload.keys()), {"success", "code", "message", "data", "traceId"}
        )

    def assert_success(self, response) -> dict:
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assert_envelope(payload)
        self.assertTrue(payload["success"], msg=payload.get("message"))
        self.assertEqual(payload["code"], "SUCCESS")
        return payload

    def assert_failure(self, response, code: str) -> dict:
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assert_envelope(payload)
        self.assertFalse(payload["success"])
        self.assertEqual(payload["code"], code)
        self.assertEqual(payload["data"], {})
        return payload
