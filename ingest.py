"""Nạp tài liệu (.docx / .pdf) vào Qdrant hybrid collection.

Chạy tiếp được: chunk nào đã có trong collection thì bỏ qua, nên ingest đứt
giữa đường chỉ cần chạy lại đúng lệnh cũ.

Dùng:
  .venv/bin/python ingest.py data/docs/a.docx data/ck/book.pdf [--recreate] [--limit N]
"""
import argparse
import hashlib
import sys
import time
from pathlib import Path

from rag import chunk, pdf_chunk, store, text_chunk


def load_chunks(p: Path):
    doc_id = hashlib.sha1(p.read_bytes()).hexdigest()[:16]
    suf = p.suffix.lower()
    if suf == ".docx":
        return doc_id, chunk.chunk_docx(p, doc_id=doc_id)
    if suf == ".pdf":
        return doc_id, pdf_chunk.chunk_pdf(p, doc_id=doc_id)
    if suf in (".md", ".markdown", ".txt"):
        return doc_id, text_chunk.chunk_text_file(p, doc_id=doc_id)
    return doc_id, []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--recreate", action="store_true", help="xoá collection rồi tạo lại")
    ap.add_argument("--limit", type=int, default=0, help="chỉ nạp N chunk đầu (để chạy thử)")
    ap.add_argument("--batch", type=int, default=32)
    args = ap.parse_args()

    store.ensure_collection(recreate=args.recreate)
    print(f"collection '{store.config.COLLECTION}' đang có {store.count()} vector", flush=True)

    for f in args.files:
        p = Path(f)
        if not p.exists():
            print(f"KHÔNG THẤY: {f}")
            continue
        doc_id, chunks = load_chunks(p)
        if not chunks:
            print(f"BỎ QUA (không đọc được): {f}")
            continue
        if args.limit:
            chunks = chunks[: args.limit]
        have = store.existing_ids(doc_id)
        todo = [c for c in chunks if store.point_id(c["doc_id"], c["chunk_index"]) not in have]
        for c in todo:
            c["term_text"] = c["text"]
        kinds = {}
        for c in chunks:
            kinds[c["chunk_type"]] = kinds.get(c["chunk_type"], 0) + 1
        print(f"{p.name}: {len(chunks)} chunk {kinds} | đã có {len(have)} | cần nạp {len(todo)}", flush=True)
        if not todo:
            continue
        t = time.time()
        n = store.upsert_chunks(todo, batch=args.batch)
        dt = time.time() - t
        rate = dt / n if n else 0
        print(f"  -> {n} chunk trong {dt:.0f}s ({rate:.2f}s/chunk)", flush=True)

    print(f"TONG: {store.count()} vector trong '{store.config.COLLECTION}'")


if __name__ == "__main__":
    main()
