"""Bọc bge-m3: một lần encode ra DENSE + SPARSE. Load lazy để tiết kiệm RAM."""
import os
import threading

import numpy as np

from . import config

_lock = threading.Lock()
_embedder = None
_reranker = None


def get_embedder():
    global _embedder
    with _lock:
        if _embedder is None:
            from FlagEmbedding import BGEM3FlagModel

            _embedder = BGEM3FlagModel(config.EMBED_MODEL, use_fp16=False, devices="cpu")
        return _embedder


def get_reranker():
    global _reranker
    with _lock:
        if _reranker is None:
            from FlagEmbedding import FlagReranker

            _reranker = FlagReranker(config.RERANK_MODEL, use_fp16=False)
        return _reranker


def to_sparse(lexical_weights: dict):
    """bge-m3 trả {token_str: weight} -> Qdrant cần (indices, values).

    Qdrant sparse vector: index là uint32. Ta băm token thành id ổn định bằng
    hash nội bộ của Qdrant-style: dùng blake2b 4 byte để tránh trùng lặp lớn.
    """
    import hashlib

    indices, values = [], []
    for tok, w in lexical_weights.items():
        if not w or w <= 0:
            continue
        h = int.from_bytes(hashlib.blake2b(tok.encode("utf-8"), digest_size=4).digest(), "big")
        indices.append(h)
        values.append(float(w))
    if not indices:
        indices, values = [0], [0.0]
    return indices, values


def encode_docs(texts):
    out = get_embedder().encode(
        texts, return_dense=True, return_sparse=True, return_colbert_vecs=False, max_length=1024
    )
    return out["dense_vecs"], out["lexical_weights"]


def encode_query(query: str):
    out = get_embedder().encode(
        [query], return_dense=True, return_sparse=True, return_colbert_vecs=False, max_length=512
    )
    dense = out["dense_vecs"][0]
    indices, values = to_sparse(out["lexical_weights"][0])
    return np.asarray(dense, dtype=np.float32), indices, values


def rerank(query: str, docs: list, top_k: int = 5):
    """Cross-encoder rerank. docs là list[str], trả list[(score, doc)] đã sắp."""
    if not docs:
        return []
    model = get_reranker()
    scores = model.compute_score([[query, d] for d in docs], normalize=True)
    if not isinstance(scores, list):
        scores = [scores]
    return sorted(zip(scores, docs), key=lambda x: -x[0])[:top_k]
