"""Đo retrieval trên bộ câu hỏi vàng: hit@1, hit@k, tuỳ chọn có rerank.

Dùng:
  HRAG_COLLECTION=kb_ck .venv/bin/python eval/eval_golden.py eval/golden_ck.json [--k 5] [--rerank]
"""
import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rag import store  # noqa: E402


def norm(s: str) -> str:
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", s)


def hits(text: str, kws) -> bool:
    t = norm(text)
    return all(norm(k) in t for k in kws)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("golden")
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--rerank", action="store_true")
    args = ap.parse_args()

    data = json.loads(Path(args.golden).read_text(encoding="utf-8"))
    qs = data["cau_hoi"]
    print(f"collection={store.config.COLLECTION} | {store.count()} vector | {len(qs)} câu | k={args.k} "
          f"| rerank={args.rerank}")

    h1 = hk = 0
    fails = []
    for item in qs:
        pts = store.hybrid_search_multi(
            item["q"], limit=max(args.k * 4, 20), collections=[store.config.COLLECTION]
        )
        docs = [p.payload.get("text", "") for p in pts]
        if args.rerank:
            from rag import embed
            scored = embed.rerank(item["q"], [d[:1500] for d in docs], top_k=len(docs))
            order = [d for _, d in scored]
            # map lại payload theo nội dung
            by_text = {p.payload.get("text", ""): p for p in pts}
            pts = [by_text.get(d) for d in order if by_text.get(d)]
        top1_ok = bool(pts) and hits(pts[0].payload.get("text", ""), item["kw"])
        topk_ok = any(hits(p.payload.get("text", ""), item["kw"]) for p in pts[: args.k])
        h1 += top1_ok
        hk += topk_ok
        mark = "OK " if top1_ok else ("k  " if topk_ok else "MISS")
        sec = pts[0].payload.get("section_no") if pts else "-"
        print(f"  [{mark}] {item['q'][:58]:58s} -> mục {sec} tr.{pts[0].payload.get('page') if pts else '-'}")
        if not topk_ok:
            fails.append(item["q"])

    print(f"\nhit@1 = {h1}/{len(qs)}   hit@{args.k} = {hk}/{len(qs)}")
    if fails:
        print("trượt hoàn toàn:")
        for f in fails:
            print("  -", f)


if __name__ == "__main__":
    main()
