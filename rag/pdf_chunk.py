"""Cắt PDF thành chunk theo chương/mục, giữ số trang để trích dẫn.

Khác với docx, PDF chỉ có dòng chữ rời: phải gộp dòng thành đoạn, nhận heading
bằng regex, bỏ header/footer lặp, rồi gom đoạn tới ~MAX_CHARS.
"""
import re
from collections import Counter
from pathlib import Path

from . import config

# heading kiểu "CHƯƠNG 3", "Chương 3: ...", "PHẦN II", "3.1.2 Tên mục"
HEAD_PATTERNS = [
    re.compile(r"^(CHƯƠNG|Chương|CHƯƠNG\s*|PHẦN|Phần|MỤC|Mục)\s+([0-9IVXLC]+)\b[.:]?\s*(.{0,90})$"),
    re.compile(r"^(\d{1,2}(?:\.\d{1,2}){0,3})\.?\s+([A-ZĐÀÁẢÃẠÂẦẤẨẪẬĂÈÉẺẼẸÊÌÍỈĨỊÒÓỎÕỌÔỒỐỔỖỘƠỜỚỞỠỢÙÚỦŨỤƯỪỨỬỮỰỲÝỶỸỴ].{2,90})$"),
]

SENT_END = re.compile(r"[\.\!\?\"”\)]$")


def page_lines(page):
    txt = page.extract_text() or ""
    return [ln.strip() for ln in txt.splitlines()]


def drop_running(lines, repeat_counter, threshold=4):
    """Bỏ dòng lặp lại nhiều lần trên các trang (tên sách, số trang)."""
    out = []
    for ln in lines:
        if not ln:
            out.append("")
            continue
        key = re.sub(r"\d+", "#", ln).strip().lower()
        if len(ln) < 90 and repeat_counter[key] >= threshold:
            continue
        out.append(ln)
    return out


def is_heading(line):
    """Heading thật: khớp mẫu, ngắn, không phải câu văn, và không kết thúc bằng dấu chấm
    (mục liệt kê "7. Giá không cao hơn 15 lần..." là item, không phải tiêu đề)."""
    if len(line) > 95 or "[" in line or "]" in line or line.rstrip().endswith("."):
        return False
    for pat in HEAD_PATTERNS:
        m = pat.match(line)
        if not m:
            continue
        # nhóm 3 = (CHƯƠNG, số, tên); nhóm 2 = (số, tên) -> phần "tên" bắt đầu ở end(1)
        rest = line[m.end(1):] if len(m.groups()) in (2, 3) else line[m.end():]
        if rest.count(". ") >= 1:      # "... 6. Lịch sử giá. Bạn đọc có lẽ..." = câu văn
            return False
        if len(rest.strip()) > 80:
            return False
        return True
    return False


LONE_HEAD = re.compile(r"^(CHƯƠNG|Chương|PHẦN|Phần|MỤC|Mục)\s+([0-9IVXLC]+)\s*$")
NO_END = (".", ":", "?", "!", ";")


def build_paragraphs(lines):
    """Gộp dòng bị ngắt giữa câu thành đoạn; tách đoạn ở heading / dòng ngắn."""
    paras, cur = [], ""
    i = 0
    while i < len(lines):
        ln = lines[i]
        if not ln:
            if cur:
                paras.append(cur)
                cur = ""
            i += 1
            continue
        # "CHƯƠNG 1" đứng riêng, tên chương nằm ở (các) dòng sau -> gộp lại thành tiêu đề
        if LONE_HEAD.match(ln):
            title = ln
            j = i + 1
            while j < len(lines):
                nxt = lines[j]
                # tên chương thường ngắn; dòng dài là câu văn mở đầu -> dừng
                if not nxt or is_heading(nxt) or len(nxt) > 70 or title.endswith(NO_END):
                    break
                cand = f"{title} {nxt}".strip()
                if len(cand) > 85:
                    break
                title = cand
                j += 1
            if cur:
                paras.append(cur)
                cur = ""
            paras.append("\x00" + title[:95])
            i = j
            continue
        if is_heading(ln):
            if cur:
                paras.append(cur)
                cur = ""
            paras.append("\x00" + ln)  # \x00 = đánh dấu heading
            i += 1
            continue
        if cur and (SENT_END.search(cur) and ln[:1].isupper() and len(cur) > 200):
            # câu trước đã kết thúc + dòng mới mở đầu hoa -> nhiều khả năng đoạn mới
            paras.append(cur)
            cur = ln
            i += 1
            continue
        cur = (cur + " " + ln).strip() if cur else ln
        i += 1
    if cur:
        paras.append(cur)
    return paras


def chunk_pdf(path, doc_id=None, extra_meta=None, max_chars=None):
    from pypdf import PdfReader

    path = Path(path)
    doc_id = doc_id or path.stem
    reader = PdfReader(str(path))
    max_chars = max_chars or config.MAX_CHARS

    raw_pages = [page_lines(p) for p in reader.pages]
    counter = Counter()
    for lines in raw_pages:
        for ln in lines:
            if ln and len(ln) < 90:
                counter[re.sub(r"\d+", "#", ln).strip().lower()] += 1

    chunks, buf, buf_len = [], [], 0
    head_path = []
    cur_chapter = ""

    def flush(page_no):
        nonlocal buf, buf_len
        if not buf:
            return
        text = "\n".join(buf).strip()
        if len(text) < 40:
            buf, buf_len = [], 0
            return
        prefix = " > ".join(head_path[-3:]) if head_path else ""
        body = f"[{prefix}]\n{text}" if prefix else text
        chunks.append(
            {
                "doc_id": doc_id,
                "doc_title": (extra_meta or {}).get("tieu_de", path.stem),
                "source": str(path),
                "chunk_index": len(chunks),
                "chunk_type": "text",
                "section_no": cur_chapter,
                "section_title": head_path[-1] if head_path else "",
                "section_path": prefix,
                "page": page_no,
                "text": body,
                **(extra_meta or {}),
            }
        )
        buf, buf_len = [], 0

    for page_no, lines in enumerate(raw_pages, 1):
        for para in build_paragraphs(drop_running(lines, counter)):
            if para.startswith("\x00"):
                title = para[1:].strip()
                for pat in HEAD_PATTERNS:
                    m = pat.match(title)
                    if m:
                        if len(m.groups()) == 3:
                            cur_chapter = f"{m.group(1)} {m.group(2)}".strip()
                        else:
                            cur_chapter = m.group(1)
                        break
                head_path = [title]
                flush(page_no)
                continue
            if len(para) > max_chars * 1.5:
                sentences = re.split(r"(?<=[\.\!\?])\s+", para)
                for s in sentences:
                    while len(s) > max_chars:          # câu dài bất thường (OCR dính)
                        if buf:
                            flush(page_no)
                        buf.append(s[:max_chars])
                        buf_len = max_chars
                        flush(page_no)
                        s = s[max_chars:]
                    if not s:
                        continue
                    if buf and buf_len + len(s) > max_chars:
                        flush(page_no)
                    buf.append(s)
                    buf_len += len(s)
                continue
            if buf and buf_len + len(para) > max_chars:
                flush(page_no)
            buf.append(para)
            buf_len += len(para)
    flush(len(raw_pages))
    return chunks


if __name__ == "__main__":
    import sys
    import statistics

    for f in sys.argv[1:]:
        cs = chunk_pdf(f)
        L = [len(c["text"]) for c in cs]
        print(f"{Path(f).name}: {len(cs)} chunk | TB {round(statistics.mean(L))} | max {max(L)} | min {min(L)}")
        print("số chương/mục:", len({c["section_no"] for c in cs}))
