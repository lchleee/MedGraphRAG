"""生成实体识别基线快照（改动 qa_service 之前运行一次）。

用途：阶段3 抽取 entity_matcher 后，用同一批输入比对识别结果是否完全一致，
保证 GraphRAG 问答链路的实体识别行为未发生任何变化。
"""

import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BACKEND_DIR))

from app.services import qa_service  # noqa: E402

TEST_SET = BACKEND_DIR.parent / "data" / "test" / "test_set.json"

EXTRA_SENTENCES = [
    "我最近经常头痛，疼的时候还想吐，看到光就难受",
    "晚上躺下两个小时都睡不着，白天没精神",
    "吃完饭老是反酸烧心，嗓子眼像有东西堵着",
    "头痛伴有畏光、恶心，持续四到七十二小时",
    "已经失眠三个月了，情绪也很低落",
]


def snapshot(text: str) -> dict:
    return {"text": text, "matched": qa_service._match_entities(text)}


def main() -> None:
    payload = json.loads(TEST_SET.read_text(encoding="utf-8"))
    questions = payload["questions"] if isinstance(payload, dict) else payload

    out = {
        "source": "qa_service._match_entities（抽取 entity_matcher 之前的基线）",
        "test_set_questions": [snapshot(q.get("question", "")) for q in questions],
        "extra_sentences": [snapshot(t) for t in EXTRA_SENTENCES],
    }
    dst = Path(__file__).resolve().parent / "entity_match_snapshot.json"
    dst.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"written: {dst}")
    print(f"questions={len(out['test_set_questions'])} extra={len(out['extra_sentences'])}")
    print("sample:", json.dumps(out["extra_sentences"][0], ensure_ascii=False))


if __name__ == "__main__":
    main()
