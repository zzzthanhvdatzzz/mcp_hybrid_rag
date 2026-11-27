"""Đo riêng tác dụng của reranker: hybrid top-10 -> bge-reranker-v2-m3 -> top-5.

Ghi kết quả từng câu ra stdout (unbuffered) để theo dõi được tiến độ.
Dùng:
  HRAG_DATA=$PWD/data_eval2 HRAG_COLLECTION=kb_ck .venv/bin/python eval/eval_rerank.py eval/golden_ck.json
"""
import json
import re
import sys
import time
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rag import embed, store  # noqa: E402

K = 5
POOL = 10
DOC_CHARS = 900


def norm(s: str) -> str:
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", s)


def hit(text: str, kws) -> bool:
    t = norm(text)
    return all(norm(k) in t for k in kws)


def main():
    golden = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))["cau_hoi"]
    print(f"kho={store.config.COLLECTION} rerank pool={POOL} k={K}", flush=True)
    t0 = time.time()
    print("nạp reranker...", flush=True)
    embed.get_reranker()
    print(f"sẵn sàng sau {time.time()-t0:.0f}s", flush=True)

    h1_no = hk_no = h1_rr = hk_rr = 0
    for i, item in enumerate(golden, 1):
        t = time.time()
        pts = store.hybrid_search(item["q"], limit=POOL)
        texts = [p.payload.get("text", "") for p in pts]
        base1 = bool(pts) and hit(texts[0], item["kw"])
        basek = any(hit(x, item["kw"]) for x in texts[:K])
        scored = embed.rerank(item["q"], [x[:DOC_CHARS] for x in texts], top_k=len(texts))
        order = [d for _, d in scored]
        by_text = {x[:DOC_CHARS]: p for x, p in zip(texts, pts)}
        rr_pts = [by_text[d] for d in order if d in by_text]
        rr_texts = [p.payload.get("text", "") for p in rr_pts]
        rr1 = bool(rr_pts) and hit(rr_texts[0], item["kw"])
        rrk = any(hit(x, item["kw"]) for x in rr_texts[:K])
        h1_no += base1
        hk_no += basek
        h1_rr += rr1
        hk_rr += rrk
        d1 = "+" if (rr1 and not base1) else ("-" if (base1 and not rr1) else "=")
        print(f"[{i:2d}/{len(golden)}] {time.time()-t:5.1f}s | hit@1 truoc={int(base1)} sau={int(rr1)} {d1} "
              f"| {item['q'][:52]}", flush=True)

    n = len(golden)
    print(f"\nKHONG RERANK: hit@1={h1_no}/{n} hit@{K}={hk_no}/{n}", flush=True)
    print(f"CO RERANK   : hit@1={h1_rr}/{n} hit@{K}={hk_rr}/{n}", flush=True)
    print(f"tong thoi gian {time.time()-t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
