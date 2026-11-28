"""MCP server: Hybrid RAG (bge-m3 dense + sparse, Qdrant RRF, tuỳ chọn rerank).

Chạy: <venv>/bin/python server.py   (stdio transport)
"""
import json
import os
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))
os.chdir(_HERE)

from mcp.server.fastmcp import FastMCP

from rag import embed, ingest_job, store

mcp = FastMCP("hybrid-rag")


def _fmt(points, rerank_query=None, top_k=None):
    out = []
    pairs = [(p.score, p) for p in points]
    if rerank_query:
        docs = [p.payload.get("text", "")[:1500] for _, p in pairs]
        scored = embed.rerank(rerank_query, docs, top_k=len(docs))
        # scored sắp theo điểm rerank; map lại theo nội dung
        idx = {id(d): i for i, d in enumerate(docs)}
        order = []
        for s, d in scored:
            order.append((s, pairs[idx[id(d)]][1]))
        pairs = order
    if top_k:
        pairs = pairs[:top_k]
    for score, p in pairs:
        pl = p.payload
        out.append(
            {
                "score": round(float(score), 4),
                "doc": pl.get("doc_title") or pl.get("doc_id"),
                "section": (pl.get("section_no") or "").strip(),
                "section_title": pl.get("section_title") or "",
                "type": pl.get("chunk_type", "text"),
                "text": pl.get("text", ""),
            }
        )
    return out


def _collections() -> list:
    env = (
        os.environ.get("HRAG_COLLECTIONS")
        or os.environ.get("HRAG_COLLECTION")
        or "kb_hybrid"
    )
    return [c.strip() for c in env.split(",") if c.strip()]


@mcp.tool()
def kb_search(query: str, top_k: int = 5, rerank: bool = False, doc_ids: str = "", collection: str = "") -> str:
    """Tìm trong kho tri thức bằng hybrid search (dense bge-m3 + sparse/BM25, fusion RRF).

    Args:
        query: câu hỏi hoặc từ khoá tiếng Việt.
        top_k: số đoạn trả về (mặc định 5).
        rerank: True để chấm lại bằng cross-encoder bge-reranker-v2-m3 (chậm hơn, chính xác hơn).
        doc_ids: danh sách doc_id cách nhau bằng dấu phẩy để giới hạn phạm vi (để trống = tất cả).
        collection: tên collection cụ thể; để trống = tra tất cả kho (kb_hybrid: tài liệu nội bộ,
                    kb_ck: sách chứng khoán).
    """
    ids = [d.strip() for d in doc_ids.split(",") if d.strip()] or None
    cols = [collection] if collection else _collections()
    with store.session() as c:
        points = store.hybrid_search_multi(
            query, limit=max(top_k * 4, 20), collections=cols, doc_filter=ids, client=c
        )
    rows = _fmt(points, rerank_query=query if rerank else None, top_k=top_k)
    if not rows:
        return json.dumps({"ket_qua": [], "ghi_chu": "Kho trống hoặc không khớp."}, ensure_ascii=False)
    return json.dumps({"ket_qua": rows}, ensure_ascii=False, indent=1)


@mcp.tool()
def kb_list_docs() -> str:
    """Liệt kê tài liệu đang có trong các kho tri thức (kèm doc_id và số chunk)."""
    docs = {}
    with store.session() as c:
        for col in _collections():
            try:
                offset = None
                while True:
                    recs, offset = c.scroll(
                        col,
                        limit=256,
                        offset=offset,
                        with_payload=["doc_id", "doc_title", "source"],
                        with_vectors=False,
                    )
                    for r in recs:
                        pl = r.payload
                        did = pl.get("doc_id")
                        e = docs.setdefault(
                            did,
                            {"doc_id": did, "title": pl.get("doc_title"), "chunks": 0, "collection": col},
                        )
                        e["chunks"] += 1
                    if offset is None:
                        break
            except Exception:
                continue
    return json.dumps({"so_tai_lieu": len(docs), "tai_lieu": list(docs.values())},
                      ensure_ascii=False, indent=1)


@mcp.tool()
def kb_stats() -> str:
    """Cho biết mỗi kho tri thức đang có bao nhiêu vector."""
    out = {}
    with store.session() as c:
        for col in _collections():
            try:
                out[col] = c.count(col).count
            except Exception as exc:
                out[col] = f"lỗi: {exc}"
    return json.dumps({"kho": out}, ensure_ascii=False, indent=1)


@mcp.tool()
def kb_ingest(paths: str, collection: str = "", recreate: bool = False) -> str:
    """Nạp thêm tài liệu (.pdf/.docx/.md/.txt) vào kho tri thức, chạy nền.

    Args:
        paths: một hoặc nhiều đường dẫn, cách nhau bằng dấu phẩy. File phải nằm trong
               thư mục được phép (mặc định: data/docs, ~/Documents, ~/Downloads).
        collection: kho đích; để trống = kho mặc định (HRAG_COLLECTIONS/HRAG_COLLECTION).
        recreate: True để xoá kho đích rồi nạp lại từ đầu (cẩn thận, mất dữ liệu cũ).

    Trả về pid + đường dẫn log ngay lập tức. Việc encode rất chậm (6–10 giây mỗi chunk),
    nên hãy gọi kb_ingest_status để hỏi tiến độ thay vì chờ.
    """
    items = [p.strip() for p in paths.split(",") if p.strip()]
    if not items:
        return json.dumps({"ok": False, "loi": ["chưa truyền đường dẫn"]}, ensure_ascii=False)
    res = ingest_job.start(items, collection=collection, recreate=recreate)
    return json.dumps(res, ensure_ascii=False, indent=1)


@mcp.tool()
def kb_ingest_status() -> str:
    """Xem tiến độ lần nạp tài liệu gần nhất (còn chạy không, đã nạp bao nhiêu chunk)."""
    return json.dumps(ingest_job.status(), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    mcp.run(transport="stdio")
