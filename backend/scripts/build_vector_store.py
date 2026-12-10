"""构建 ChromaDB 医学文本向量库。

读取 data/imported/chunks.json，使用 Sentence Transformers 嵌入模型
（.env 中 EMBEDDING_MODEL，默认 BAAI/bge-small-zh-v1.5）生成向量，
连同来源元数据存入 ChromaDB 持久化目录（.env 中 CHROMA_PATH）。

说明：
    - 重建式导入：先删除已有集合再重建，保证重复运行结果一致；
    - 国内网络建议先设置环境变量 HF_ENDPOINT=https://hf-mirror.com
      加速嵌入模型下载（脚本会自动设置默认值）。

用法（在 backend 目录下）：
    python scripts/build_vector_store.py
"""

import json
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

# 国内网络下默认走 hf-mirror 镜像下载嵌入模型（用户显式设置时不覆盖）
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")

from chromadb import PersistentClient  # noqa: E402

from app.config import Config  # noqa: E402

CHUNKS_FILE = BACKEND_DIR.parent / "data" / "imported" / "chunks.json"
COLLECTION_NAME = "medical_chunks"
BATCH_SIZE = 32


def main() -> int:
    chunks = json.loads(CHUNKS_FILE.read_text(encoding="utf-8"))
    if not chunks:
        print(f"[失败] {CHUNKS_FILE} 中没有文本片段")
        return 1

    print(f"共 {len(chunks)} 条文本片段，加载嵌入模型 {Config.EMBEDDING_MODEL} ……")
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(Config.EMBEDDING_MODEL)

    client = PersistentClient(path=str(Config.CHROMA_PATH))
    try:
        client.delete_collection(COLLECTION_NAME)
    except Exception:  # noqa: BLE001 集合不存在时忽略
        pass
    collection = client.get_or_create_collection(COLLECTION_NAME)

    for start in range(0, len(chunks), BATCH_SIZE):
        batch = chunks[start:start + BATCH_SIZE]
        texts = [c["content"] for c in batch]
        embeddings = model.encode(texts, normalize_embeddings=True).tolist()
        collection.add(
            ids=[c["chunk_id"] for c in batch],
            embeddings=embeddings,
            documents=texts,
            metadatas=[
                {
                    "document_id": c["document_id"],
                    "title": c["title"],
                    "source_name": c["source_name"],
                    "source_url": c["source_url"],
                    "language": c["language"],
                }
                for c in batch
            ],
        )
        print(f"  已写入 {min(start + BATCH_SIZE, len(chunks))}/{len(chunks)}")

    total = collection.count()
    print("=== ChromaDB 构建完成 ===")
    print(f"持久化目录：{Config.CHROMA_PATH}")
    print(f"集合：{COLLECTION_NAME}，向量条数：{total}")
    if total != len(chunks):
        print("[失败] 入库数量与期望不一致")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
