"""验证 ChromaDB 向量检索效果。

对若干典型医学问题执行语义检索，输出命中的片段与相似度，
用于人工确认检索质量。

用法（在 backend 目录下）：
    python scripts/test_retrieval.py
"""

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.services import retrieval_service  # noqa: E402

TEST_QUERIES = [
    "高血压有哪些常见症状",
    "二甲双胍是治疗什么的",
    "糖尿病可能引起哪些并发症",
    "心梗需要做哪些检查",
]


def main() -> int:
    for query in TEST_QUERIES:
        print(f"\n问题：{query}")
        try:
            items = retrieval_service.search(query, top_k=3)
        except retrieval_service.RetrievalServiceError as exc:
            print(f"[失败] {exc}")
            return 1
        if not items:
            print("  （无结果）")
            continue
        for rank, item in enumerate(items, 1):
            preview = item["content"][:60].replace("\n", " ")
            print(f"  {rank}. [{item['score']:.3f}] {item['title']} | {preview}…")
    print("\n[成功] 向量检索链路正常")
    return 0


if __name__ == "__main__":
    sys.exit(main())
