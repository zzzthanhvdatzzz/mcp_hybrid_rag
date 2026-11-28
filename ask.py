"""Hỏi kho tri thức ngay trên terminal, không cần MCP hay Hermes.

Dùng:
  .venv/bin/python ask.py "nến nhấn chìm là gì"
  HRAG_COLLECTION=kb_ck .venv/bin/python ask.py "stopping volume" -k 3 --rerank
"""
import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from rag import store  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("query", nargs="+")
    ap.add_argument("-k", type=int, default=5, help="số đoạn in ra")
    ap.add_argument("--rerank", action="store_true", help="chấm lại bằng cross-encoder (chậm)")
    ap.add_argument("--collection", default="", help="mặc định: tất cả kho trong HRAG_COLLECTIONS")
    ap.add_argument("--full", action="store_true", help="in toàn bộ đoạn, không cắt 500 ký tự")
    args = ap.parse_args()
    q = " ".join(args.query)

    cols = [args.collection] if args.collection else [
        c.strip()
        for c in (
            os.environ.get("HRAG_COLLECTIONS")
            or os.environ.get("HRAG_COLLECTION")
            or "kb_hybrid"
        ).split(",")
        if c.strip()
    ]
    with store.session() as c:
        try:
            pts = store.hybrid_search_multi(q, limit=max(args.k * 4, 20), collections=cols, client=c)
        except Exception as exc:
            print(f"Không mở được kho: {exc}")
            print("Nếu Qdrant đang bị tiến trình khác giữ, thử lại sau hoặc dùng HRAG_QDRANT_URL.")
            return 1

    if args.rerank and pts:
        from rag import embed

        scored = embed.rerank(q, [p.payload.get("text", "")[:900] for p in pts], top_k=len(pts))
        by = {p.payload.get("text", "")[:900]: p for p in pts}
        pts = [by[d] for _, d in scored if d in by]

    if not pts:
        print("Không tìm thấy đoạn nào. Kho có thể trống — chạy ingest.py trước.")
        return 0

    for i, p in enumerate(pts[: args.k], 1):
        pl = p.payload
        where = []
        if pl.get("doc_title"):
            where.append(pl["doc_title"])
        if pl.get("section_no"):
            where.append(f"mục {pl['section_no']}")
        if pl.get("page"):
            where.append(f"tr.{pl['page']}")
        text = pl.get("text", "")
        if not args.full:
            text = text[:500].replace("\n", " ")
        print(f"\n[{i}] {' | '.join(where)}  (điểm {p.score:.3f})")
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
