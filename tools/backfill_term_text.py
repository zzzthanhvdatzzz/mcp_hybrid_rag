"""Gán payload term_text = text cho các chunk cũ (đã nạp trước khi có nhánh exact-match).

Không encode lại gì — chỉ set_payload, nên tính bằng giây cho vài nghìn điểm.
Dùng: .venv/bin/python tools/backfill_term_text.py
"""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from qdrant_client import models  # noqa: E402

from rag import store  # noqa: E402

COLS = [c.strip() for c in os.environ.get("HRAG_COLLECTIONS", "kb_hybrid,kb_ck").split(",") if c.strip()]


def open_with_retry(tries=12, delay=10):
    last = None
    for i in range(tries):
        try:
            return store.open_client()
        except Exception as exc:  # khoá Qdrant -> chờ
            last = exc
            print(f"  kho đang bị giữ, thử lại sau {delay}s ({i+1}/{tries})", flush=True)
            time.sleep(delay)
    raise RuntimeError(f"không mở được kho: {last}")


def main():
    c = open_with_retry()
    try:
        for col in COLS:
            try:
                c.get_collection(col)
            except Exception:
                print(f"{col}: chưa có, bỏ qua", flush=True)
                continue
            # index text cho field term_text (idempotent)
            try:
                c.create_payload_index(
                    collection_name=col,
                    field_name="term_text",
                    field_schema=models.PayloadSchemaType.TEXT,
                )
                print(f"{col}: đã tạo/tái sử dụng payload index term_text", flush=True)
            except Exception as exc:
                print(f"{col}: index term_text -> {exc}", flush=True)

            todo, offset = [], None
            while True:
                recs, offset = c.scroll(
                    col, limit=256, offset=offset, with_payload=["text", "term_text"], with_vectors=False
                )
                for r in recs:
                    pl = r.payload or {}
                    if not pl.get("term_text"):
                        todo.append((str(r.id), pl.get("text", "")))
                if offset is None:
                    break

            t = time.time()
            for pid, text in todo:
                c.set_payload(col, payload={"term_text": text}, points=[pid])
            print(f"{col}: backfill {len(todo)} điểm trong {time.time()-t:.1f}s", flush=True)

        # đếm kiểm chứng
        for col in COLS:
            try:
                n_all = c.count(col, exact=True).count
            except Exception:
                continue
            print(f"{col}: tổng {n_all} vector", flush=True)
    finally:
        try:
            c.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
