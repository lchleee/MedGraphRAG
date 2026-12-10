"""健康评估配置加载与校验。

规则与问卷配置独立存放在 ``configs/`` 目录下（JSON），不写死在前端，
也不需要修改代码即可调整阈值、问卷版本与来源信息。

配置在进程内按文件修改时间缓存：修改 JSON 后无需重启服务即可生效。
"""

import hashlib
import json
import re
from pathlib import Path

CONFIG_DIR = Path(__file__).resolve().parent / "configs"
DISEASES_FILE = CONFIG_DIR / "diseases.json"
QUESTIONNAIRE_DIR = CONFIG_DIR / "questionnaires"
RULES_DIR = CONFIG_DIR / "rules"
SAFETY_FLAGS_FILE = CONFIG_DIR / "safety_flags.json"

DISEASE_ID_PATTERN = re.compile(r"^[a-z][a-z0-9_]{1,31}$")
ENTITY_ID_PATTERNS = {
    "graph.diseaseId": re.compile(r"^DIS-\d{3}$"),
    "graph.anchorSymptomIds": re.compile(r"^SYM-\d{3}$"),
}
SUPPORTED_STATUS = ("demo", "verified")

REQUIRED_PROJECT_FIELDS = (
    "id",
    "name",
    "shortName",
    "summary",
    "status",
    "statusLabel",
    "estimatedMinutes",
    "questionnaireVersion",
    "ruleVersion",
    "graph",
    "instrument",
    "audience",
    "flow",
    "notes",
    "redFlags",
    "sources",
)


class ConfigError(Exception):
    """评估配置缺失或格式不合法。"""


_cache: dict | None = None
_cache_key: tuple | None = None


def _file_signature() -> tuple:
    """配置目录的 (路径, mtime, size) 签名，用于缓存失效判断。"""
    sig = []
    for path in sorted(CONFIG_DIR.rglob("*.json")):
        stat = path.stat()
        sig.append((str(path), round(stat.st_mtime, 3), stat.st_size))
    return tuple(sig)


def _read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ConfigError(f"配置文件不存在：{path.name}") from exc
    except json.JSONDecodeError as exc:
        raise ConfigError(f"配置文件 {path.name} 不是合法 JSON：{exc}") from exc


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ConfigError(message)


def _validate_project(project: dict, index: int) -> None:
    label = f"projects[{index}]"
    _require(isinstance(project, dict), f"{label} 必须是对象")
    for field in REQUIRED_PROJECT_FIELDS:
        _require(field in project, f"{label} 缺少字段 {field}")

    _require(bool(DISEASE_ID_PATTERN.match(str(project["id"]))),
             f"{label}.id 必须是小写字母开头的标识符：{project['id']!r}")
    _require(project["status"] in SUPPORTED_STATUS,
             f"{label}.status 必须是 {'、'.join(SUPPORTED_STATUS)} 之一")
    _require(project["questionnaireVersion"].strip() != "", f"{label}.questionnaireVersion 不能为空")
    _require(project["ruleVersion"].strip() != "", f"{label}.ruleVersion 不能为空")

    graph = project["graph"]
    _require(isinstance(graph, dict), f"{label}.graph 必须是对象")
    disease_id = graph.get("diseaseId")
    if disease_id is not None:
        _require(bool(ENTITY_ID_PATTERNS["graph.diseaseId"].match(str(disease_id))),
                 f"{label}.graph.diseaseId 必须形如 DIS-008，或为 null")
    for symptom_id in graph.get("anchorSymptomIds") or []:
        _require(bool(ENTITY_ID_PATTERNS["graph.anchorSymptomIds"].match(str(symptom_id))),
                 f"{label}.graph.anchorSymptomIds 中的 {symptom_id!r} 不是合法症状实体 ID")

    instrument = project["instrument"]
    _require(isinstance(instrument, dict), f"{label}.instrument 必须是对象")
    for field in ("kind", "name", "licenseStatus", "licenseNote", "basedOn", "verification"):
        _require(field in instrument, f"{label}.instrument 缺少字段 {field}")

    audience = project["audience"]
    _require(isinstance(audience, dict), f"{label}.audience 必须是对象")
    _require(len(audience.get("applicable") or []) > 0, f"{label}.audience.applicable 不能为空")
    _require(len(audience.get("notApplicable") or []) > 0, f"{label}.audience.notApplicable 不能为空")

    for field in ("flow", "notes", "redFlags", "sources"):
        _require(isinstance(project[field], list) and len(project[field]) > 0,
                 f"{label}.{field} 必须是非空数组")
    for source in project["sources"]:
        _require(bool(source.get("name")) and bool(source.get("url")),
                 f"{label}.sources 每条都必须含 name 与 url")


def _validate(payload: dict) -> None:
    _require(isinstance(payload, dict), "diseases.json 顶层必须是对象")
    _require(bool(payload.get("schemaVersion")), "diseases.json 缺少 schemaVersion")
    _require(bool(payload.get("disclaimer")), "diseases.json 缺少 disclaimer")
    projects = payload.get("projects")
    _require(isinstance(projects, list) and len(projects) > 0, "projects 必须是非空数组")

    seen: set[str] = set()
    for index, project in enumerate(projects):
        _validate_project(project, index)
        pid = project["id"]
        _require(pid not in seen, f"评估项目 id 重复：{pid}")
        seen.add(pid)


def load_diseases(force: bool = False) -> dict:
    """读取并校验评估项目配置（按文件签名缓存）。"""
    global _cache, _cache_key

    signature = _file_signature()
    if not force and _cache is not None and _cache_key == signature:
        return _cache

    payload = _read_json(DISEASES_FILE)
    _validate(payload)
    payload["_signature"] = hashlib.md5(
        json.dumps(signature, ensure_ascii=False).encode("utf-8")).hexdigest()
    _cache = payload
    _cache_key = signature
    return payload


def reset_cache() -> None:
    """清空配置缓存（测试与配置热更新使用）。"""
    global _cache, _cache_key
    _cache = None
    _cache_key = None


def list_projects() -> list[dict]:
    """返回评估项目列表（附带问卷/规则是否已就绪的标记）。"""
    return [_public_view(project) for project in load_diseases()["projects"]]


def get_project(disease_id: str) -> dict | None:
    """按 id 获取评估项目；不存在时返回 None。"""
    disease_id = (disease_id or "").strip()
    for project in load_diseases()["projects"]:
        if project["id"] == disease_id:
            return _public_view(project)
    return None


def _public_view(project: dict) -> dict:
    """补充由配置文件存在性推导出的状态字段，返回给前端的安全视图。"""
    view = dict(project)
    questionnaire_file = QUESTIONNAIRE_DIR / f"{project['id']}.json"
    rules_file = RULES_DIR / f"{project['id']}.json"
    count, conditional = _questionnaire_stats(questionnaire_file)
    view["questionnaireReady"] = questionnaire_file.exists()
    view["rulesReady"] = rules_file.exists()
    view["questionCount"] = count
    view["conditionalQuestionCount"] = conditional
    return view


def _questionnaire_stats(path: Path) -> tuple[int | None, int | None]:
    """返回 (题目总数, 条件题数量)；问卷缺失或非法时返回 (None, None)。"""
    if not path.exists():
        return None, None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None, None
    questions = payload.get("questions")
    if not isinstance(questions, list):
        return None, None
    conditional = sum(1 for question in questions if isinstance(question, dict) and question.get("showIf"))
    return len(questions), conditional
