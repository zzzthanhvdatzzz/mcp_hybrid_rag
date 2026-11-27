"""Lớp Qdrant: named vector dense + sparse, query hợp nhất bằng RRF."""
import os
import uuid

from qdrant_client import QdrantClient, models

from . import config, embed
from .terms import extract_latin_terms

_client = None


def open_client():
    """Client dùng một lần: mở, dùng, đóng — để không giữ khoá Qdrant embedded."""
    url = os.environ.get("HRAG_QDRANT_URL")
    if url:
        return QdrantClient(url=url, timeout=30)
    return QdrantClient(path=str(config.QDRANT_PATH))


class _Session:
    """with store.session() as c: ...  -> tự đóng, nhả khoá khi ra khỏi block."""

    def __enter__(self):
        self.c = open_client()
        return self.c

    def __exit__(self, *exc):
        try:
            self.c.close()
        except Exception:
            pass
        return False


def session():
    return _Session()


def get_client():
    """Client cache cho tiến trình CLI (ingest/eval). Server nên dùng session()."""
    global _client
    if _client is None:
        _client = open_client()
    return _client


def ensure_collection(recreate=False):
    c = get_client()
    exists = c.collection_exists(config.COLLECTION)
    if exists and recreate:
        c.delete_collection(config.COLLECTION)
        exists = False
    if not exists:
        c.create_collection(
            collection_name=config.COLLECTION,
            vectors_config={
                config.DENSE_NAME: models.VectorParams(
                    size=config.DENSE_DIM, distance=models.Distance.COSINE
                )
            },
            sparse_vectors_config={config.SPARSE_NAME: models.SparseVectorParams()},
        )
        c.create_payload_index(
            collection_name=config.COLLECTION,
            field_name="term_text",
            field_schema=models.PayloadSchemaType.TEXT,
        )
    return c


def point_id(doc_id: str, chunk_index: int) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{doc_id}#{chunk_index}"))


def upsert_chunks(chunks, batch=None, progress=True):
    c = ensure_collection()
    batch = batch or 32
    done = 0
    for i in range(0, len(chunks), batch):
        part = chunks[i : i + batch]
        texts = [ch["text"] for ch in part]
        dense_vecs, lex = embed.encode_docs(texts)
        points = []
        for ch, dv, lw in zip(part, dense_vecs, lex):
            idx, val = embed.to_sparse(lw)
            payload = {k: v for k, v in ch.items()}
            payload.setdefault("term_text", ch.get("text", ""))
            points.append(
                models.PointStruct(
                    id=point_id(ch["doc_id"], ch["chunk_index"]),
                    vector={
                        config.DENSE_NAME: dv.tolist(),
                        config.SPARSE_NAME: models.SparseVector(indices=idx, values=val),
                    },
                    payload=payload,
                )
            )
        c.upsert(config.COLLECTION, points, wait=True)
        done += len(points)
        if progress:
            print(f"  ... {done}/{len(chunks)} chunk", flush=True)
    return done


def hybrid_search(query: str, limit=20, prefetch_limit=50, doc_filter=None, collection=None, client=None):
    """Dense + BM25-style sparse, fusion RRF. Trả list models.ScoredPoint."""
    col = collection or config.COLLECTION
    c = client or get_client()
    dense, idx, val = embed.encode_query(query)
    flt = None
    if doc_filter:
        flt = models.Filter(
            must=[models.FieldCondition(key="doc_id", match=models.MatchAny(any=list(doc_filter)))]
        )
    res = c.query_points(
        collection_name=col,
        prefetch=[
            models.Prefetch(
                query=dense.tolist(),
                using=config.DENSE_NAME,
                limit=prefetch_limit,
                filter=flt,
            ),
            models.Prefetch(
                query=models.SparseVector(indices=idx, values=val),
                using=config.SPARSE_NAME,
                limit=prefetch_limit,
                filter=flt,
            ),
        ],
        query=models.FusionQuery(fusion=models.Fusion.RRF),
        limit=limit,
        with_payload=True,
    )
    return res.points


def dense_only(query: str, limit=20):
    c = ensure_collection()
    dense, _, _ = embed.encode_query(query)
    res = c.query_points(
        collection_name=config.COLLECTION,
        query=dense.tolist(),
        using=config.DENSE_NAME,
        limit=limit,
        with_payload=True,
    )
    return res.points


RRF_K = 60


def merge_rrf(result_lists, limit=20):
    """Gộp nhiều danh sách ScoredPoint bằng RRF: score = Σ 1/(k + rank)."""
    acc = {}
    for points in result_lists:
        for rank, p in enumerate(points, start=1):
            key = str(p.id)
            if key not in acc:
                acc[key] = [0.0, p]
            acc[key][0] += 1.0 / (RRF_K + rank)
    ranked = sorted(acc.values(), key=lambda x: -x[0])[:limit]
    out = []
    for score, p in ranked:
        p.score = score
        out.append(p)
    return out


EXACT_BOOST = float(os.environ.get("HRAG_EXACT_BOOST", "0.6"))
EXACT_APPEND = float(os.environ.get("HRAG_EXACT_APPEND", "0.25"))


def blend_exact(hybrid_points, exact_points, limit=20):
    """Nhánh từ khoá chỉ để THƯỞNG, không chen ngang hàng.

    - Chunk đã nằm trong kết quả hybrid mà khớp thuật ngữ -> cộng điểm thưởng.
    - Chunk chỉ có ở nhánh từ khoá -> thêm vào nhưng xếp sau (hạng thấp hơn).
    Nhờ vậy thứ tự hybrid không bị đảo, mà ca trượt vẫn được cứu.
    """
    if not exact_points:
        return hybrid_points[:limit]
    ex_rank = {str(p.id): i for i, p in enumerate(exact_points, start=1)}
    scored, seen = [], set()
    for rank, p in enumerate(hybrid_points, start=1):
        s = 1.0 / (RRF_K + rank)
        r = ex_rank.get(str(p.id))
        if r:
            s += EXACT_BOOST / (RRF_K + r)
        p.score = s
        scored.append(p)
        seen.add(str(p.id))
    for rank, p in enumerate(exact_points, start=1):
        if str(p.id) in seen:
            continue
        p.score = EXACT_APPEND / (RRF_K + rank)
        scored.append(p)
    scored.sort(key=lambda x: -x.score)
    return scored[:limit]


def exact_term_search(
    query: str, limit: int = 20, collection: str | None = None, client=None, doc_filter=None
):
    """Tìm chính xác thuật ngữ Latin trên field payload 'term_text' bằng Qdrant MatchText."""
    terms = extract_latin_terms(query, strong_only=True)
    if not terms:
        return []
    col = collection or config.COLLECTION
    c = client or get_client()
    candidates = {}  # point_id -> (Record, matched_terms_set)
    try:
        for term in terms:
            must = [models.FieldCondition(key="term_text", match=models.MatchText(text=term))]
            if doc_filter:
                must.append(
                    models.FieldCondition(key="doc_id", match=models.MatchAny(any=list(doc_filter)))
                )
            recs, _ = c.scroll(
                collection_name=col,
                scroll_filter=models.Filter(must=must),
                limit=max(limit * 2, 20),
                with_payload=True,
                with_vectors=False,
            )
            for r in recs:
                key = str(r.id)
                if key not in candidates:
                    candidates[key] = [r, set()]
                candidates[key][1].add(term)
    except Exception:
        return []

    if not candidates:
        return []

    def _rank_key(item):
        rec, matched = item
        pl = rec.payload or {}
        txt = (pl.get("term_text") or pl.get("text") or "").lower()
        exact_len = sum(len(t) for t in terms if t in txt)
        exact_cnt = sum(1 for t in terms if t in txt)
        return (exact_len, len(matched), exact_cnt)

    ordered = sorted(candidates.values(), key=_rank_key, reverse=True)[:limit]
    return [
        models.ScoredPoint(
            id=rec.id,
            version=0,
            score=max(0.001, round(1.0 - 0.01 * i, 4)),
            payload=rec.payload,
        )
        for i, (rec, _) in enumerate(ordered)
    ]


def hybrid_search_multi(query: str, limit=20, collections=None, prefetch_limit=50, doc_filter=None, client=None):
    """Hybrid RRF trong từng collection, rồi RRF lần hai để gộp các nguồn."""
    cols = collections or [config.COLLECTION]
    merged_src = []
    for col in cols:
        try:
            merged_src.append(
                hybrid_search(
                    query, limit=prefetch_limit, prefetch_limit=prefetch_limit,
                    doc_filter=doc_filter, collection=col, client=client,
                )
            )
        except Exception as exc:  # collection chưa tồn tại -> bỏ qua, không làm sập tool
            print(f"[warn] bỏ qua collection {col}: {exc}", flush=True)
    if not merged_src:
        return []
    base = merged_src[0] if len(merged_src) == 1 else merge_rrf(merged_src, limit=prefetch_limit)
    exact_src = []
    for col in cols:
        exact_src.extend(
            exact_term_search(
                query, limit=prefetch_limit, collection=col, client=client, doc_filter=doc_filter,
            )
        )
    if not exact_src:
        return base[:limit]
    uniq = {}
    for p in sorted(exact_src, key=lambda x: -x.score):
        uniq.setdefault(str(p.id), p)
    return blend_exact(base, list(uniq.values()), limit=limit)


def count():
    return get_client().count(config.COLLECTION).count


def existing_ids(doc_id: str) -> set:
    """Id các chunk đã nạp của một tài liệu — dùng để chạy tiếp khi ingest bị đứt."""
    c = get_client()
    ids, offset = set(), None
    flt = models.Filter(
        must=[models.FieldCondition(key="doc_id", match=models.MatchValue(value=doc_id))]
    )
    while True:
        recs, offset = c.scroll(
            config.COLLECTION, limit=512, offset=offset, scroll_filter=flt,
            with_payload=False, with_vectors=False,
        )
        ids.update(str(r.id) for r in recs)
        if offset is None:
            break
    return ids
