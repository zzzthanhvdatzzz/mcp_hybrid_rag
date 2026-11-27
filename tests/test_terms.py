"""Unit test cho rag.terms và nhánh merge_rrf / exact_term_search trong rag.store."""
from types import SimpleNamespace

from rag import store
from rag.terms import extract_latin_terms


def _pt(pid, score=1.0, text=""):
    return SimpleNamespace(id=pid, score=score, payload={"text": text})


def test_extract_latin_terms_queries():
    # 1. Câu hỏi có cụm thường + viết tắt chuyên ngành
    assert extract_latin_terms("dấu hiệu stopping volume trong VSA là gì") == [
        "stopping volume",
        "vsa",
    ]
    # 2. Cụm "no demand" + tên riêng
    assert extract_latin_terms("Vyckoff nói gì về dấu hiệu no demand") == [
        "vyckoff",
        "no demand",
    ]
    # 3. Thuật ngữ đơn viết hoa chữ đầu
    assert extract_latin_terms("nến Doji cho biết điều gì về thị trường") == ["doji"]
    # 4. Cụm trong ngoặc đơn
    assert extract_latin_terms(
        "mô hình nến búa ngược (inverted hammer) xuất hiện ở đâu và nghĩa là gì"
    ) == ["inverted hammer"]
    # 5. Nhiều chỉ báo có chữ hoa, số, viết tắt ngắn
    assert extract_latin_terms("cách kết hợp RSI, MACD, EMA20 và KL với POC") == [
        "rsi",
        "macd",
        "ema20",
        "kl",
        "poc",
    ]
    # 6. Thuần tiếng Việt có dấu -> rỗng
    assert extract_latin_terms("ba yếu tố cấu thành một cây nến Nhật là gì") == []
    # 7. Thuần tiếng Việt không dấu -> rỗng
    assert extract_latin_terms("dau hieu khoi luong tren thi truong chung khoan la gi") == []
    # 8. Có từ dừng tiếng Anh + từ ngắn < 2 ký tự -> bỏ hết từ nhiễu
    assert extract_latin_terms("what is the stopping volume in VSA a b 1") == [
        "stopping volume",
        "vsa",
    ]
    # 9. Không trùng lặp và giới hạn tối đa 5 cụm
    res = extract_latin_terms("VSA, VPA, RSI, MACD, BOS, FVG, EMA, VSA")
    assert res == ["vsa", "vpa", "rsi", "macd", "bos"]
    # 10. Chuỗi rỗng hoặc chỉ toàn số
    assert extract_latin_terms("") == []
    assert extract_latin_terms("giá tăng 15 lần trong 2024") == []


def test_merge_rrf_with_third_source():
    # Hai nguồn đầu (dense/sparse từ các collection) không có chunk "c_exact" ở top
    src1 = [_pt("a", 0.9, "chunk a"), _pt("b", 0.8, "chunk b"), _pt("c", 0.7, "chunk c")]
    src2 = [_pt("d", 0.9, "chunk d"), _pt("b", 0.85, "chunk b"), _pt("e", 0.6, "chunk e")]
    # Nguồn thứ ba (exact_term_search) đưa "c" lên hạng 1 và thêm "f"
    src3 = [_pt("c", 1.0, "stopping volume c"), _pt("f", 0.99, "stopping volume f")]

    merged = store.merge_rrf([src1, src2, src3], limit=5)
    ids = [p.id for p in merged]

    assert len(merged) == 5
    # "b" (có ở src1#2, src2#2) và "c" (src1#3, src3#1) đứng đầu
    assert set(ids[:2]) == {"b", "c"}
    assert "f" in ids
    # Điểm giảm dần theo thứ tự RRF
    scores = [p.score for p in merged]
    assert scores == sorted(scores, reverse=True)
    # Kiểm tra đúng công thức Σ 1/(60 + rank) cho "c" (rank 3 ở src1, rank 1 ở src3)
    c_point = next(p for p in merged if p.id == "c")
    expected_c = 1.0 / (store.RRF_K + 3) + 1.0 / (store.RRF_K + 1)
    assert abs(c_point.score - expected_c) < 1e-9


def test_exact_term_search_graceful_on_missing_field_or_error():
    class BrokenClient:
        def scroll(self, **kwargs):
            raise RuntimeError("index missing")

    assert store.exact_term_search("dấu hiệu stopping volume trong VSA", client=BrokenClient()) == []
    assert store.exact_term_search("dấu hiệu khối lượng thị trường", client=BrokenClient()) == []
