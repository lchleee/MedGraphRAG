"""医学文本向量检索服务。

基于 ChromaDB 与 Sentence Transformers 实现语义检索，
供普通 RAG 与 GraphRAG 问答链路调用。嵌入模型与集合的
构建方式见 scripts/build_vector_store.py。
"""

import os
from pathlib import Path

import chromadb

# 国内网络下默认走 hf-mirror 镜像下载嵌入模型（用户显式设置时不覆盖）
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")

from app.config import Config

COLLECTION_NAME = "medical_chunks"

_model = None
_collection = None


class RetrievalServiceError(Exception):
    """向量检索异常（库未构建、模型加载失败等）。"""

    def __init__(self, message: str):
        super().__init__(message)
        self.detail = message


def _get_model():
    global _model
    if _model is None:
        try:
            from sentence_transformers import SentenceTransformer

            # 优先离线加载本地缓存，避免每次请求都联网检查模型更新
            # （国内网络下联网检查会阻塞数十秒，严重影响首次问答响应时间）
            try:
                _model = SentenceTransformer(Config.EMBEDDING_MODEL, local_files_only=True)
            except Exception:  # noqa: BLE001 本地无缓存时回退为在线下载
                _model = SentenceTransformer(Config.EMBEDDING_MODEL)
        except Exception as exc:  # noqa: BLE001
            raise RetrievalServiceError(
                f"嵌入模型加载失败：{exc}"
            ) from exc
    return _model


def _get_collection():
    global _collection
    if _collection is None:
        path = Path(str(Config.CHROMA_PATH))
        if not path.exists():
            raise RetrievalServiceError(
                "向量库不存在，请先运行 scripts/build_vector_store.py 构建"
            )
        client = chromadb.PersistentClient(path=str(path))
        try:
            _collection = client.get_collection(COLLECTION_NAME)
        except Exception as exc:  # noqa: BLE001
            raise RetrievalServiceError(
                f"向量集合 {COLLECTION_NAME} 不存在，请先构建向量库"
            ) from exc
    return _collection


def search(query: str, top_k: int = 5) -> list[dict]:
    """按语义相似度检索文本片段，返回按相似度降序排列的证据列表。"""
    query = (query or "").strip()
    if not query:
        return []
    model = _get_model()
    collection = _get_collection()

    embedding = model.encode(query, normalize_embeddings=True).tolist()
    result = collection.query(
        query_embeddings=[embedding],
        n_results=min(top_k, collection.count()),
        include=["documents", "metadatas", "distances"],
    )

    items = []
    for doc_id, doc, meta, dist in zip(
        result["ids"][0],
        result["documents"][0],
        result["metadatas"][0],
        result["distances"][0],
    ):
        # 集合使用 l2 空间并配以归一化向量：平方欧氏距离 d = 2 - 2·cos，
        # 故余弦相似度 cos = 1 - d/2（此前直接用 1-d 会得到 2·cos-1，口径不符）
        score = round(1.0 - float(dist) / 2.0, 4)
        items.append(
            {
                "chunk_id": doc_id,
                "content": doc,
                "score": score,
                **meta,
            }
        )
    return items


def is_ready() -> bool:
    """向量库是否已构建（用于健康检查与降级提示）。"""
    try:
        return _get_collection().count() > 0
    except RetrievalServiceError:
        return False


def close():
    global _model, _collection
    _model = None
    _collection = None
