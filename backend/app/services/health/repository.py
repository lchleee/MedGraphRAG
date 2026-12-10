"""健康评估记录的 SQLite 持久化。

设计要点：
- 只在本模块出现 SQL，其他服务通过函数调用，便于替换存储实现；
- 评估记录按匿名会话（session_id）隔离，删除时校验归属；
- 规则引擎结果（rule_result）与 LLM 解释（report_content）分列存储，
  保证风险等级永远可追溯到规则版本，不会被模型输出覆盖；
- 不保存姓名、电话、证件号等与评估无关的敏感信息。
"""

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from app.config import Config

SCHEMA_VERSION = "1"

RECORD_STATUSES = ("draft", "evaluated", "reported", "failed")
LLM_STATUSES = ("pending", "ok", "unavailable")

_RECORD_UPDATABLE = {
    "status",
    "age",
    "sex",
    "duration",
    "questionnaire_version",
    "rule_version",
    "graph_disease_id",
}

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS health_assessment_records (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    assessment_type TEXT NOT NULL,
    graph_disease_id TEXT,
    status TEXT NOT NULL,
    questionnaire_version TEXT NOT NULL,
    rule_version TEXT NOT NULL,
    age INTEGER,
    sex TEXT,
    duration TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_ha_records_session
    ON health_assessment_records (session_id, created_at DESC);

CREATE TABLE IF NOT EXISTS health_assessment_symptoms (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    record_id TEXT NOT NULL REFERENCES health_assessment_records (id) ON DELETE CASCADE,
    symptom_name TEXT NOT NULL,
    graph_entity_id TEXT,
    duration TEXT,
    frequency TEXT,
    severity TEXT,
    extraction_source TEXT NOT NULL,
    confirmed INTEGER NOT NULL DEFAULT 0,
    raw_text TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_ha_symptoms_record
    ON health_assessment_symptoms (record_id);

CREATE TABLE IF NOT EXISTS health_assessment_answers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    record_id TEXT NOT NULL REFERENCES health_assessment_records (id) ON DELETE CASCADE,
    question_id TEXT NOT NULL,
    answer_value TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (record_id, question_id)
);

CREATE TABLE IF NOT EXISTS health_assessment_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    record_id TEXT NOT NULL UNIQUE REFERENCES health_assessment_records (id) ON DELETE CASCADE,
    risk_level TEXT NOT NULL,
    rule_result TEXT NOT NULL,
    evidence TEXT NOT NULL,
    report_content TEXT,
    llm_status TEXT NOT NULL DEFAULT 'pending',
    llm_error TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS health_assessment_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    assessment_type TEXT NOT NULL,
    rule_code TEXT NOT NULL,
    rule_description TEXT NOT NULL,
    rule_expression TEXT NOT NULL,
    rule_source TEXT NOT NULL,
    rule_version TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL,
    UNIQUE (assessment_type, rule_code, rule_version)
);

CREATE TABLE IF NOT EXISTS health_assessment_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


class RepositoryError(Exception):
    """评估记录读写失败。"""


_schema_ready_paths: set[str] = set()


def db_path() -> Path:
    return Path(str(Config.ASSESSMENT_DB_PATH))


def _now() -> str:
    # 与项目既有时间戳风格保持一致：本地时间、秒级 ISO 8601
    return datetime.now().isoformat(timespec="seconds")


@contextmanager
def connection():
    """短连接上下文，自动提交/回滚并启用外键。"""
    path = db_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(path), timeout=10)
    except (OSError, sqlite3.Error) as exc:
        raise RepositoryError(f"评估数据库不可用：{exc}") from exc

    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        _ensure_schema(conn)
        yield conn
        conn.commit()
    except sqlite3.Error as exc:
        conn.rollback()
        raise RepositoryError(f"评估记录读写失败：{exc}") from exc
    finally:
        conn.close()


def _ensure_schema(conn: sqlite3.Connection) -> None:
    """首次连接某数据库文件时建表（幂等）。"""
    marker = str(db_path().resolve())
    if marker in _schema_ready_paths:
        return
    conn.execute("PRAGMA journal_mode = WAL")
    conn.executescript(SCHEMA_SQL)
    conn.execute(
        "INSERT OR REPLACE INTO health_assessment_meta (key, value) VALUES (?, ?)",
        ("schema_version", SCHEMA_VERSION),
    )
    conn.execute(
        "INSERT OR REPLACE INTO health_assessment_meta (key, value) VALUES (?, ?)",
        ("initialized_at", _now()),
    )
    conn.commit()
    _schema_ready_paths.add(marker)


def init_db() -> None:
    """显式初始化数据库（服务启动自检与测试使用）。"""
    with connection() as conn:
        conn.execute("SELECT 1 FROM health_assessment_meta LIMIT 1")


def reset_schema_cache() -> None:
    """清除建表缓存（测试切换数据库文件时使用）。"""
    _schema_ready_paths.clear()


def schema_version() -> str | None:
    with connection() as conn:
        row = conn.execute(
            "SELECT value FROM health_assessment_meta WHERE key = ?", ("schema_version",)
        ).fetchone()
    return row["value"] if row else None


def _row_to_record(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "sessionId": row["session_id"],
        "assessmentType": row["assessment_type"],
        "graphDiseaseId": row["graph_disease_id"],
        "status": row["status"],
        "questionnaireVersion": row["questionnaire_version"],
        "ruleVersion": row["rule_version"],
        "age": row["age"],
        "sex": row["sex"],
        "duration": row["duration"],
        "createdAt": row["created_at"],
        "updatedAt": row["updated_at"],
    }


def create_record(
    session_id: str,
    assessment_type: str,
    questionnaire_version: str,
    rule_version: str,
    graph_disease_id: str | None = None,
    age: int | None = None,
    sex: str | None = None,
    duration: str | None = None,
    status: str = "draft",
) -> dict:
    """创建一条评估记录（草稿）。"""
    if status not in RECORD_STATUSES:
        raise RepositoryError(f"非法的记录状态：{status}")
    record_id = "HAR-" + uuid.uuid4().hex[:12]
    now = _now()
    with connection() as conn:
        conn.execute(
            "INSERT INTO health_assessment_records ("
            " id, session_id, assessment_type, graph_disease_id, status,"
            " questionnaire_version, rule_version, age, sex, duration, created_at, updated_at"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                record_id,
                session_id,
                assessment_type,
                graph_disease_id,
                status,
                questionnaire_version,
                rule_version,
                age,
                sex,
                duration,
                now,
                now,
            ),
        )
    return get_record(record_id)


def get_record(record_id: str) -> dict | None:
    with connection() as conn:
        row = conn.execute(
            "SELECT * FROM health_assessment_records WHERE id = ?", (record_id,)
        ).fetchone()
    return _row_to_record(row) if row else None


def list_records(session_id: str, limit: int = 20, offset: int = 0) -> list[dict]:
    limit = max(1, min(int(limit), 100))
    offset = max(0, int(offset))
    with connection() as conn:
        rows = conn.execute(
            "SELECT * FROM health_assessment_records "
            "WHERE session_id = ? ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
            (session_id, limit, offset),
        ).fetchall()
    return [_row_to_record(row) for row in rows]


def count_records(session_id: str) -> int:
    with connection() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS c FROM health_assessment_records WHERE session_id = ?",
            (session_id,),
        ).fetchone()
    return int(row["c"])


def update_record(record_id: str, **fields) -> dict | None:
    """按白名单更新记录字段。"""
    unknown = set(fields) - _RECORD_UPDATABLE
    if unknown:
        raise RepositoryError(f"不支持更新的字段：{'、'.join(sorted(unknown))}")
    if not fields:
        return get_record(record_id)

    assignments = ", ".join(f"{name} = ?" for name in fields)
    values = list(fields.values()) + [_now(), record_id]
    with connection() as conn:
        conn.execute(
            f"UPDATE health_assessment_records SET {assignments}, updated_at = ? WHERE id = ?",
            values,
        )
    return get_record(record_id)


def delete_record(record_id: str, session_id: str) -> bool:
    """删除记录（仅限同一匿名会话），关联数据级联删除。"""
    with connection() as conn:
        cursor = conn.execute(
            "DELETE FROM health_assessment_records WHERE id = ? AND session_id = ?",
            (record_id, session_id),
        )
    return cursor.rowcount > 0


# ---------------------------------------------------------------------------
# 结构化症状
# ---------------------------------------------------------------------------

def save_symptoms(record_id: str, symptoms: list[dict]) -> None:
    """整体替换某条记录的结构化症状（保存用户确认后的结果）。"""
    now = _now()
    with connection() as conn:
        conn.execute("DELETE FROM health_assessment_symptoms WHERE record_id = ?", (record_id,))
        for item in symptoms:
            conn.execute(
                "INSERT INTO health_assessment_symptoms ("
                " record_id, symptom_name, graph_entity_id, duration, frequency,"
                " severity, extraction_source, confirmed, raw_text, created_at"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    record_id,
                    item.get("symptomName") or item.get("symptom_name") or "",
                    item.get("graphEntityId") or item.get("graph_entity_id"),
                    item.get("duration"),
                    item.get("frequency"),
                    item.get("severity"),
                    item.get("extractionSource") or item.get("extraction_source") or "manual",
                    1 if (item.get("confirmed") if "confirmed" in item else True) else 0,
                    item.get("rawText") or item.get("raw_text"),
                    now,
                ),
            )


def get_symptoms(record_id: str) -> list[dict]:
    with connection() as conn:
        rows = conn.execute(
            "SELECT * FROM health_assessment_symptoms WHERE record_id = ? ORDER BY id",
            (record_id,),
        ).fetchall()
    return [
        {
            "symptomName": row["symptom_name"],
            "graphEntityId": row["graph_entity_id"],
            "duration": row["duration"],
            "frequency": row["frequency"],
            "severity": row["severity"],
            "extractionSource": row["extraction_source"],
            "confirmed": bool(row["confirmed"]),
            "rawText": row["raw_text"],
        }
        for row in rows
    ]


# ---------------------------------------------------------------------------
# 问卷答案
# ---------------------------------------------------------------------------

def save_answers(record_id: str, answers: list[dict]) -> None:
    """保存答案（按 question_id 覆盖写入）。"""
    now = _now()
    with connection() as conn:
        for item in answers:
            conn.execute(
                "INSERT INTO health_assessment_answers ("
                " record_id, question_id, answer_value, created_at"
                ") VALUES (?, ?, ?, ?) "
                "ON CONFLICT (record_id, question_id) "
                "DO UPDATE SET answer_value = excluded.answer_value, created_at = excluded.created_at",
                (
                    record_id,
                    item["questionId"],
                    json.dumps(item.get("value"), ensure_ascii=False),
                    now,
                ),
            )


def get_answers(record_id: str) -> dict:
    """返回 {question_id: value}。"""
    with connection() as conn:
        rows = conn.execute(
            "SELECT question_id, answer_value FROM health_assessment_answers WHERE record_id = ?",
            (record_id,),
        ).fetchall()
    return {row["question_id"]: json.loads(row["answer_value"]) for row in rows}


# ---------------------------------------------------------------------------
# 报告
# ---------------------------------------------------------------------------

def save_report(
    record_id: str,
    risk_level: str,
    rule_result: dict,
    evidence: dict,
    llm_status: str = "pending",
) -> None:
    """写入/覆盖规则结果与证据（LLM 解释另行更新，不覆盖 risk_level）。"""
    if llm_status not in LLM_STATUSES:
        raise RepositoryError(f"非法的模型状态：{llm_status}")
    now = _now()
    with connection() as conn:
        conn.execute(
            "INSERT INTO health_assessment_reports ("
            " record_id, risk_level, rule_result, evidence, report_content,"
            " llm_status, llm_error, created_at, updated_at"
            ") VALUES (?, ?, ?, ?, NULL, ?, NULL, ?, ?) "
            "ON CONFLICT (record_id) DO UPDATE SET "
            " risk_level = excluded.risk_level,"
            " rule_result = excluded.rule_result,"
            " evidence = excluded.evidence,"
            " report_content = NULL,"
            " llm_status = excluded.llm_status,"
            " llm_error = NULL,"
            " updated_at = excluded.updated_at",
            (
                record_id,
                risk_level,
                json.dumps(rule_result, ensure_ascii=False),
                json.dumps(evidence, ensure_ascii=False),
                llm_status,
                now,
                now,
            ),
        )


def update_report_content(
    record_id: str,
    report_content: dict | None,
    llm_status: str,
    llm_error: str | None = None,
) -> None:
    if llm_status not in LLM_STATUSES:
        raise RepositoryError(f"非法的模型状态：{llm_status}")
    with connection() as conn:
        conn.execute(
            "UPDATE health_assessment_reports"
            " SET report_content = ?, llm_status = ?, llm_error = ?, updated_at = ?"
            " WHERE record_id = ?",
            (
                json.dumps(report_content, ensure_ascii=False) if report_content is not None else None,
                llm_status,
                llm_error,
                _now(),
                record_id,
            ),
        )


def get_report(record_id: str) -> dict | None:
    with connection() as conn:
        row = conn.execute(
            "SELECT * FROM health_assessment_reports WHERE record_id = ?", (record_id,)
        ).fetchone()
    if not row:
        return None
    return {
        "recordId": row["record_id"],
        "riskLevel": row["risk_level"],
        "ruleResult": json.loads(row["rule_result"]),
        "evidence": json.loads(row["evidence"]),
        "reportContent": json.loads(row["report_content"]) if row["report_content"] else None,
        "llmStatus": row["llm_status"],
        "llmError": row["llm_error"],
        "createdAt": row["created_at"],
        "updatedAt": row["updated_at"],
    }


def delete_report(record_id: str) -> bool:
    with connection() as conn:
        cursor = conn.execute(
            "DELETE FROM health_assessment_reports WHERE record_id = ?", (record_id,)
        )
    return cursor.rowcount > 0


# ---------------------------------------------------------------------------
# 规则配置快照
# ---------------------------------------------------------------------------

def sync_rules(assessment_type: str, rules: list[dict], rule_version: str) -> int:
    """把当前规则配置写入数据库快照表，保证历史记录可追溯到规则版本。"""
    now = _now()
    written = 0
    with connection() as conn:
        for rule in rules:
            conn.execute(
                "INSERT INTO health_assessment_rules ("
                " assessment_type, rule_code, rule_description, rule_expression,"
                " rule_source, rule_version, enabled, updated_at"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT (assessment_type, rule_code, rule_version) DO UPDATE SET "
                " rule_description = excluded.rule_description,"
                " rule_expression = excluded.rule_expression,"
                " rule_source = excluded.rule_source,"
                " enabled = excluded.enabled,"
                " updated_at = excluded.updated_at",
                (
                    assessment_type,
                    rule.get("code"),
                    rule.get("description", ""),
                    json.dumps(rule.get("expression", {}), ensure_ascii=False),
                    rule.get("source", ""),
                    rule_version,
                    int(bool(rule.get("enabled", True))),
                    now,
                ),
            )
            written += 1
    return written


def get_rules(assessment_type: str, rule_version: str | None = None) -> list[dict]:
    query = "SELECT * FROM health_assessment_rules WHERE assessment_type = ?"
    params: list = [assessment_type]
    if rule_version:
        query += " AND rule_version = ?"
        params.append(rule_version)
    query += " ORDER BY rule_code"
    with connection() as conn:
        rows = conn.execute(query, params).fetchall()
    return [
        {
            "code": row["rule_code"],
            "description": row["rule_description"],
            "expression": json.loads(row["rule_expression"]),
            "source": row["rule_source"],
            "version": row["rule_version"],
            "enabled": bool(row["enabled"]),
        }
        for row in rows
    ]
