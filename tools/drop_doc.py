"""Xoá toàn bộ chunk của một tài liệu khỏi collection (theo doc_id).

Dùng: HRAG_COLLECTION=kb_ck .venv/bin/python tools/drop_doc.py <doc_id>
     .venv/bin/python tools/drop_doc.py --list     # liệt kê doc_id đang có
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from qdrant_client import models  # noqa: E402

from rag import store  # noqa: E402


def list_docs():
    c = store.get_client()
    docs, offset = {}, None
    while True:
        recs, offset = c.scroll(store.config.COLLECTION, limit=512, offset=offset,
                                with_payload=["doc_id", "doc_title"], with_vectors=False)
        for r in recs:
            did = r.payload.get("doc_id")
            docs.setdefault(did, {"n": 0, "title": r.payload.get("doc_title")})["n"] += 1
        if offset is None:
            break
    print(f"collection {store.config.COLLECTION} — {store.count()} vector, {len(docs)} tài liệu")
    for did, v in docs.items():
        print(f"  {did}  {v['n']:5d} chunk  {v['title']}")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return
    if sys.argv[1] == "--list":
        list_docs()
        return
    did = sys.argv[1]
    c = store.get_client()
    c.delete(store.config.COLLECTION,
             points_selector=models.FilterSelector(filter=models.Filter(
                 must=[models.FieldCondition(key="doc_id", match=models.MatchValue(value=did))])))
    print(f"đã xoá doc_id={did} | còn {store.count()} vector")


if __name__ == "__main__":
    main()
