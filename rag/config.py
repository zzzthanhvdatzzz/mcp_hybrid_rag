"""Cấu hình chung cho hệ Hybrid RAG."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("HRAG_DATA", ROOT / "data"))
QDRANT_PATH = DATA / "qdrant"
COLLECTION = os.environ.get("HRAG_COLLECTION", "kb_hybrid")

EMBED_MODEL = os.environ.get("HRAG_EMBED_MODEL", "BAAI/bge-m3")
RERANK_MODEL = os.environ.get("HRAG_RERANK_MODEL", "BAAI/bge-reranker-v2-m3")

DENSE_DIM = 1024
DENSE_NAME = "dense"
SPARSE_NAME = "sparse"

# Cắt chunk
MAX_CHARS = 900
MIN_CHARS = 220
OVERLAP_CHARS = 120

DATA.mkdir(parents=True, exist_ok=True)
