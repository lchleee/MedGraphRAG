"""句子级证据对齐。

生成式模型给出的「依据：证据1、证据2」是整段回答的引用，无法说明**哪一句话**
依据了哪一条证据。本模块在回答生成之后，逐句确定证据归属，供前端标注。

判定顺序（优先使用模型自报，其次用文本核对兜底）：

1. ``explicit``  句子内联标注了证据编号且编号有效，如「冠心病（图谱2、图谱5）」
2. ``inferred``  句子与某条证据的字符三元组覆盖率 ≥ 0.34（多为复述或紧贴证据改写）
3. ``partial``   覆盖率 0.20–0.34（改写、合并，只部分重合）
4. ``none``      未找到依据；若模型标注了不存在的编号，则额外给出 ``invalid_ids``

这样的分工是刻意的：**「哪句话引了哪条证据」由模型声明，系统负责核对编号是否真实存在、
是否在本次检索结果中**——而不是由系统猜。字面匹配只作为没有内联标注时的兜底。

阈值与切分规则在模块常量中定义；调整需同步更新实验记录与前端图例。
"""

import re

SENTENCE_SPLIT_RE = re.compile(r"(?<=[。！？!?])|\n")
# 列表项起始标记（-、*、•、1.、1、）
BULLET_START_RE = re.compile(r"^\s*(?:[-*•]|\d+[.、])\s*")
# 换行后紧跟列表项时，在换行处断句，避免整段列表合并成一句
BULLET_LINE_RE = re.compile(r"\n\s*(?=(?:[-*•]|\d+[.、])\s)")
# 内联引用：括号（中英文均可）内出现「图谱k」或「证据k」
INLINE_GROUP_RE = re.compile(r"[（(]([^（()）]*?(?:图谱\d+|证据\d+)[^（()）]*?)[）)]")
EVIDENCE_ID_RE = re.compile(r"(图谱\d+|证据\d+)")
NORMALIZE_RE = re.compile(r"[^\u4e00-\u9fa5a-zA-Z0-9]")

SUPPORTED_THRESHOLD = 0.34
PARTIAL_THRESHOLD = 0.20
MIN_SENTENCE_CHARS = 6
MAX_EVIDENCE_PER_SENTENCE = 4


def _trigrams(text: str) -> set[str]:
    clean = NORMALIZE_RE.sub("", text or "")
    if len(clean) < 3:
        return set()
    return {clean[i:i + 3] for i in range(len(clean) - 2)}


def extract_inline_ids(sentence: str) -> list[str]:
    """提取句子内联标注的证据编号（按出现顺序去重）。"""
    ids: list[str] = []
    for group in INLINE_GROUP_RE.findall(sentence or ""):
        for evidence_id in EVIDENCE_ID_RE.findall(group):
            if evidence_id not in ids:
                ids.append(evidence_id)
    return ids


def split_sentences(answer: str) -> list[str]:
    """把回答切分为句子，去掉末尾的「依据：…」行与空句。

    处理两类特殊情形：
    - 「依据」行可能紧跟在正文句号之后（同一行），按最后一次出现的「依据：」截断；
    - 列表型回答（每行以 -、•、1. 开头）在换行处断句，使每个列表项成为独立句子，
      否则整段列表会合并成一句，句级引用失去意义。
    """
    body = answer or ""
    cut = max(body.rfind("依据："), body.rfind("依据:"))
    if cut > 0:
        body = body[:cut]

    merged: list[str] = []
    buffer = ""
    for part in SENTENCE_SPLIT_RE.split(body):
        piece = (part or "").strip()
        if not piece:
            continue
        # 遇到新的列表项时，先结束上一句
        if BULLET_START_RE.match(piece) and buffer.strip():
            merged.append(buffer)
            buffer = ""
        buffer += piece
        if piece.endswith(("。", "！", "？", "!", "?", ".", "）")):
            merged.append(buffer)
            buffer = ""
    if buffer.strip():
        merged.append(buffer)

    cleaned = []
    for sentence in merged:
        stripped = BULLET_START_RE.sub("", sentence).strip()
        text = NORMALIZE_RE.sub("", stripped)
        # 过滤空句与「引导句」（以冒号结尾，如「可能并发症包括：」），它们不是论断
        if not text or stripped.endswith(("：", ":")):
            continue
        cleaned.append(stripped)
    return cleaned


def align(answer: str, evidence: list[dict]) -> list[dict]:
    """把回答的每个句子对齐到证据。

    Returns:
        [{"index", "text", "evidence_ids", "status", "score", "invalid_ids"}, ...]
        status ∈ explicit / inferred / partial / none
    """
    valid_ids = {item.get("evidence_id") for item in evidence if item.get("evidence_id")}
    candidates = [
        (item.get("evidence_id") or f"证据{i}", _trigrams(item.get("content", "")))
        for i, item in enumerate(evidence, 1)
    ]

    result = []
    for index, sentence in enumerate(split_sentences(answer), 1):
        grams = _trigrams(sentence)
        entry = {
            "index": index,
            "text": sentence,
            "evidence_ids": [],
            "status": "none",
            "score": 0.0,
            "invalid_ids": [],
        }

        # 1) 模型内联标注优先
        inline_ids = extract_inline_ids(sentence)
        if inline_ids:
            entry["evidence_ids"] = inline_ids[:MAX_EVIDENCE_PER_SENTENCE]
            entry["invalid_ids"] = [i for i in inline_ids if i not in valid_ids]
            entry["status"] = "explicit" if not entry["invalid_ids"] else "none"
            result.append(entry)
            continue

        # 2) 字面覆盖率兜底
        if len(grams) >= MIN_SENTENCE_CHARS and candidates:
            scored = []
            for evidence_id, ev_grams in candidates:
                if ev_grams:
                    scored.append((len(grams & ev_grams) / len(grams), evidence_id))
            if scored:
                scored.sort(key=lambda item: (-item[0], item[1]))
                best_score, best_id = scored[0]
                entry["score"] = round(best_score, 3)
                if best_score >= SUPPORTED_THRESHOLD:
                    entry["status"] = "inferred"
                    floor = max(SUPPORTED_THRESHOLD, best_score - 0.05)
                    entry["evidence_ids"] = [
                        evidence_id for score, evidence_id in scored if score >= floor
                    ][:MAX_EVIDENCE_PER_SENTENCE]
                elif best_score >= PARTIAL_THRESHOLD:
                    entry["status"] = "partial"
                    entry["evidence_ids"] = [best_id]

        result.append(entry)

    return result


def support_rate(sentences: list[dict]) -> float:
    """有明确依据（模型内联或字面高重合）的句子比例。"""
    if not sentences:
        return 0.0
    supported = sum(1 for s in sentences if s["status"] in ("explicit", "inferred"))
    return round(supported / len(sentences), 4)


def coverage_rate(sentences: list[dict]) -> float:
    """含部分依据（explicit + inferred + partial）的句子比例。"""
    if not sentences:
        return 0.0
    covered = sum(1 for s in sentences if s["status"] in ("explicit", "inferred", "partial"))
    return round(covered / len(sentences), 4)


def citation_validity(sentences: list[dict]) -> tuple[int, int]:
    """返回 (模型自报的引用总数, 其中编号无效的数量)，用于计算引用准确率。

    只统计模型自己写出的编号（内联标注），系统推断出的 inferred/partial 不计入。
    """
    total = sum(len(s["evidence_ids"]) for s in sentences if s["status"] == "explicit")
    invalid = sum(len(s["invalid_ids"]) for s in sentences)
    return total + invalid, invalid
