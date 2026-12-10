"""中文别名 → 标准实体的匹配（问答链路与健康评估共用）。

本模块从 ``qa_service`` 抽取而来：GraphRAG 问答与健康评估都需要「在自然语言中
识别医学实体」，此前该逻辑以私有函数形式存在于 ``qa_service`` 中。抽取后：

- ``qa_service`` 保留同名私有函数作为薄封装，行为与错误类型不变；
- 健康评估模块直接使用公共接口，不再依赖问答模块的私有实现。

匹配规则与原先一致：按别名长度降序扫描，同一实体只保留首次命中的别名。
"""

import json
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = BACKEND_DIR.parent / "data" / "imported"

_alias_index: dict | None = None


class EntityMatcherError(Exception):
    """别名词典加载失败。"""


def reset_cache() -> None:
    """清空字典缓存（测试使用）。"""
    global _alias_index
    _alias_index = None


def load_alias_index() -> dict:
    """加载「中文别名 → 标准实体」索引（进程内缓存）。"""
    global _alias_index
    if _alias_index is None:
        alias_file = DATA_DIR / "aliases.json"
        try:
            rows = json.loads(alias_file.read_text(encoding="utf-8"))
        except OSError as exc:
            raise EntityMatcherError(f"别名映射表加载失败（{alias_file}）：{exc}") from exc
        _alias_index = {
            row["alias"]: {"entity_id": row["entity_id"], "entity_type": row["entity_type"]}
            for row in rows
        }
    return _alias_index


def match_entities(text: str) -> list[dict]:
    """在文本中扫描别名（按别名长度降序优先匹配），返回去重后的实体列表。"""
    text = text or ""
    index = load_alias_index()
    matched: dict[str, dict] = {}
    for alias in sorted(index, key=len, reverse=True):
        if alias in text:
            info = index[alias]
            if info["entity_id"] not in matched:
                matched[info["entity_id"]] = {"alias": alias, **info}
    return list(matched.values())
