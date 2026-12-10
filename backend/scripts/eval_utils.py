"""对照实验评价脚本共用工具：要点匹配、引用解析、可疑断言检测。"""

import json
import re
from pathlib import Path

NUM_UNIT_RE = re.compile(
    r"\d+(?:\.\d+)?\s*(?:mg|毫克|μg|微克|g|克|ml|毫升|IU|单位|片|粒|小时|分钟|天|周|个月|次|%|％|岁)"
)
CITATION_SECTION_RE = re.compile(r"依据[：:]\s*(.+)", re.S)
CITATION_NUM_RE = re.compile(r"证据\s*(\d+)")


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_jsonl(path: Path) -> list[dict]:
    rows = []
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def normalize(text: str) -> str:
    return re.sub(r"\s+", "", (text or "")).lower()


def hit_key_points(question: dict, answer: str) -> tuple[list[str], list[str]]:
    """返回 (命中要点标签, 未命中要点标签)。"""
    text = normalize(answer)
    hit, miss = [], []
    for kp in question.get("key_points", []):
        alts = [normalize(a) for a in kp.get("alts", [kp["label"]])]
        if any(alt and alt in text for alt in alts):
            hit.append(kp["label"])
        else:
            miss.append(kp["label"])
    return hit, miss


def parse_citations(answer: str) -> list[int]:
    """解析回答末尾「依据：…」中的证据序号。

    模型可能写成「依据：证据1、证据2」「依据：1、2、3」「依据：[1][2]」，
    三种写法都要能识别。
    """
    match = CITATION_SECTION_RE.search(answer or "")
    if not match:
        return []
    section = match.group(1)
    numbers = CITATION_NUM_RE.findall(section)
    if not numbers:
        numbers = re.findall(r"\d+", section)
    return sorted({int(n) for n in numbers})


def evidence_citation_check(answer: str, evidence: list[dict]) -> tuple[list[int], list[int], bool]:
    """返回 (引用序号列表, 越界序号列表, 是否有效)。"""
    cited = parse_citations(answer)
    out_of_range = [n for n in cited if n < 1 or n > len(evidence)]
    return cited, out_of_range, bool(cited) and not out_of_range


def numeric_claims(answer: str) -> list[str]:
    return [m.group(0) for m in NUM_UNIT_RE.finditer(answer or "")]


def unsupported_entities(answer: str, evidence: list[dict], question: dict, kb_names: set[str]) -> list[str]:
    """回答中提及、但既不在本次证据也不在问题中的知识库实体名。

    这是「可能缺乏证据支持」的提示，不等于幻觉：模型可能用自身知识补充正确内容，
    需要人工判断该断言是否与可靠资料冲突。
    """
    text = normalize(answer)
    evidence_text = normalize(" ".join(e.get("content", "") for e in evidence) + question["question"])
    found = []
    for name in kb_names:
        if len(name) < 2:
            continue
        if normalize(name) in text and normalize(name) not in evidence_text:
            found.append(name)
    return found


def build_kb_names(entities_path: Path) -> set[str]:
    entities = load_json(entities_path)
    names = set()
    for e in entities:
        names.add(e["name_zh"])
        names.update(e.get("aliases", []))
    return names
