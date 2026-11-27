"""Trích xuất thuật ngữ Latin (ASCII) từ câu hỏi tiếng Việt để tìm chính xác."""
import re

# Các viết tắt/ký hiệu chuyên ngành ngắn đã biết (so sánh theo lowercase)
KNOWN_TERMS = frozenset({
    "vsa", "vpa", "rsi", "macd", "bos", "fvg", "ema", "sma", "kl", "poc",
})

# Tiền tố chỉ hợp lệ khi đứng liền trước một thuật ngữ đáng tìm (vd "no demand")
PHRASE_PREFIX_WORDS = frozenset({"no"})

# Từ dừng tiếng Anh
EN_STOPWORDS = frozenset({
    "the", "an", "of", "in", "on", "at", "to", "for", "from", "by", "with",
    "about", "as", "into", "like", "through", "after", "over", "between",
    "out", "against", "during", "without", "before", "under", "around",
    "among", "is", "are", "was", "were", "be", "been", "being", "have",
    "has", "had", "do", "does", "did", "will", "would", "shall", "should",
    "may", "might", "must", "can", "could", "what", "which", "who", "whom",
    "whose", "when", "where", "why", "how", "this", "that", "these", "those",
    "it", "its", "they", "them", "their", "we", "us", "our", "you", "your",
    "he", "him", "his", "she", "her", "me", "my", "and", "or", "but", "nor",
    "not", "so", "yet", "if", "then", "else", "than", "too", "very", "just",
    "also", "only", "more", "most", "some", "any", "all", "each", "every",
    "both", "few", "many", "much", "other", "another", "such", "own", "same",
})

# Từ tiếng Việt không dấu thông thường (hàm từ + từ phổ thông + từ chứng khoán tiếng Việt)
VI_COMMON_WORDS = frozenset({
    "va", "la", "gi", "cua", "cho", "trong", "ngoai", "tren", "duoi", "giua",
    "voi", "cung", "nhung", "nhu", "khi", "neu", "thi", "ma", "hoac", "hay",
    "vi", "vay", "nen", "boi", "tai", "sao", "nao", "bao", "nhieu", "may",
    "co", "khong", "chua", "chang", "duoc", "bi", "phai", "can", "muon", "se",
    "da", "dang", "vua", "moi", "sap", "con", "het", "rat", "qua", "lam",
    "dung", "sai", "tot", "xau", "cao", "thap", "dai", "ngan", "lon", "nho",
    "manh", "yeu", "nhanh", "cham", "khac", "giong", "nhau", "mot", "hai",
    "ba", "bon", "nam", "sau", "bay", "tam", "chin", "muoi", "tram", "nghin",
    "trieu", "cac", "tung", "moi", "vai", "toan", "phan", "dau", "cuoi",
    "len", "xuong", "vao", "ra", "den", "tu", "theo", "bang", "ve", "qua",
    "lai", "di", "o", "tuy", "mac", "rieng", "ngay", "chinh", "ban", "minh",
    "toi", "ta", "chung", "ho", "anh", "chi", "em", "ong", "nguoi", "cai",
    "chiec", "cay", "quyen", "cuon", "sach", "lieu", "bai", "viet", "trang",
    "muc", "chuong", "khoi", "luong", "hieu", "truong", "giao", "dich",
    "khoan", "phieu", "xu", "huong", "dao", "chieu", "tich", "luy", "phoi",
    "nhat", "gia", "mua", "tang", "giam", "dinh", "day", "vung", "tro",
    "khang", "cu", "mo", "hinh", "chu", "ky", "duong", "trung", "binh",
    "dong", "tien", "von", "loi", "nhuan", "rui", "ro", "ly", "thuyet",
    "nguyen", "tac", "phuong", "phap", "cach", "bieu", "khung", "thoi",
    "gian", "phien", "hom", "nay", "tuan", "thang", "truoc", "loai", "nghia",
    "tac", "dac", "diem", "nhan", "biet", "xac", "so", "sanh", "canh", "gan",
    "xa", "noi", "cau", "thanh", "than", "bong", "duoi", "chot", "diem",
    "song", "chuyen", "thuc", "te", "kinh", "nghiem", "luu", "quan",
    "thuong", "pho", "bien", "xuat", "hien", "buoc", "viec", "giup", "them",
    "xem", "tim", "hoi", "tra", "chon", "thay", "doi", "deu", "khap", "nua",
    "thoi", "cat", "lo", "ap", "luc", "thieu", "hut", "can", "kiet", "bung",
    "no", "dot", "chuan", "ti", "le", "cong", "doanh", "nghiep", "san",
    "lenh", "khop", "dat", "huy", "sua", "rut", "nap", "ky", "quy", "don",
    "bien", "on", "an", "toi", "uu", "chien", "luoc", "ke", "hoach",
    "dieu", "kien", "hop", "giai", "thich", "tom", "tat", "tiet", "tong",
    "nang", "sau", "tin", "ten", "don", "son", "bat", "mat", "sat", "vat",
    "hang", "nha", "nuoc", "day", "nhien", "phu", "ho",
})

# Tách giữ nguyên vị trí dấu câu và khoảng trắng để nhận biết các từ đứng liền nhau
_TOKEN_RE = re.compile(r"\s+|[,.;:!?()\[\]{}\"'“”‘’/\\]+|[^\s,.;:!?()\[\]{}\"'“”‘’/\\]+")


def _classify_token(tok: str) -> str | None:
    """Phân loại token: 'standalone' | 'prefix' | None (bỏ qua)."""
    if not tok or len(tok) < 2 or not tok.isascii():
        return None
    if not any(c.isalpha() for c in tok):
        return None
    low = tok.lower()
    if low in KNOWN_TERMS:
        return "standalone"
    if low in PHRASE_PREFIX_WORDS:
        return "prefix"
    if low in EN_STOPWORDS or low in VI_COMMON_WORDS:
        return None
    has_upper = any(c.isupper() for c in tok)
    has_digit = any(c.isdigit() for c in tok)
    if has_upper or has_digit:
        return "standalone"
    # Từ thường toàn chữ thường: bỏ từ quá ngắn (2 ký tự) dễ trùng âm tiết Việt
    return "standalone" if len(tok) >= 3 else None


def extract_latin_terms(query: str, strong_only: bool = False) -> list[str]:
    """Trả về tối đa 5 cụm thuật ngữ Latin (lowercase, không trùng) trong query.

    strong_only=True: chỉ giữ cụm nhiều từ ("stopping volume") hoặc viết tắt chuyên
    ngành đã biết ("VSA"). Dùng cho nhánh tìm chính xác, để một từ tiếng Anh đơn lẻ
    như "dow" hay "volume" không kéo lệch thứ tự kết quả hybrid.
    """
    if not query:
        return []

    phrases: list[str] = []
    buf: list[tuple[str, str]] = []  # (token_lower, kind)

    def flush():
        nonlocal buf
        if buf and any(kind == "standalone" for _, kind in buf):
            phrases.append(" ".join(tok for tok, _ in buf))
        buf = []

    for m in _TOKEN_RE.finditer(query):
        part = m.group(0)
        if part.isspace():
            continue
        if re.fullmatch(r"[,.;:!?()\[\]{}\"'“”‘’/\\]+", part):
            flush()
            continue
        tok = part.strip("-_'")
        kind = _classify_token(tok)
        if kind is None:
            flush()
        else:
            buf.append((tok.lower(), kind))
    flush()

    seen: set[str] = set()
    out: list[str] = []
    for ph in phrases:
        if strong_only and " " not in ph and ph not in KNOWN_TERMS:
            continue
        if ph not in seen:
            seen.add(ph)
            out.append(ph)
            if len(out) >= 5:
                break
    return out
