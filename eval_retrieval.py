"""So sánh retrieval: dense-only vs hybrid RRF. In mục + điểm để soi tay."""
import sys
import time

from rag import embed, store

QUERIES = [
    "Hệ thống làm những việc gì",
    "ai chịu trách nhiệm kiểm tra chất lượng tủ điện",
    "bảng chức năng cốt lõi",
    "mục tiêu của hệ thống sổ trạng thái số",
]


def show(title, points, t):
    print(f"\n### {title}  ({t:.1f}s)")
    for p in points[:3]:
        pl = p.payload
        txt = pl["text"].replace("\n", " ")[:110]
        print(f"  [{p.score:.4f}] mục {pl.get('section_no') or '-'} "
              f"({pl.get('chunk_type')}) {pl.get('section_title','')[:40]}")
        print(f"        {txt}")


def main():
    t0 = time.time()
    print("nạp model + Qdrant...", flush=True)
    embed.get_embedder()
    print(f"vector trong kho: {store.count()}")
    for q in QUERIES:
        print(f"\n=== {q!r}")
        t = time.time()
        d = store.dense_only(q, limit=10)
        td = time.time() - t
        t = time.time()
        h = store.hybrid_search(q, limit=10)
        th = time.time() - t
        show("DENSE-ONLY", d, td)
        show("HYBRID RRF", h, th)
        d_ids = [str(p.id) for p in d[:3]]
        h_ids = [str(p.id) for p in h[:3]]
        print(f"  -> trùng top3: {len(set(d_ids) & set(h_ids))}/3 | "
              f"nhánh sparse có mặt trong top3 hybrid: "
              f"{'có' if h_ids != d_ids else 'không đổi'}")
    print(f"\ntổng {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
