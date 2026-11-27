"""Chunk tài liệu theo cây heading, giữ số mục để trích dẫn."""
import re
import sys
from pathlib import Path

from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph

from . import config

HEADING_RE = re.compile(r"^Heading\s*(\d)$", re.I)
NUM_RE = re.compile(r"^((?:\d+\.)+\d*|[IVX]+\.)+\s*")


def iter_blocks(doc):
    """Duyệt paragraph + table theo đúng thứ tự trong body."""
    body = doc.element.body
    for child in body.iterchildren():
        tag = child.tag.split("}")[-1]
        if tag == "p":
            yield Paragraph(child, doc)
        elif tag == "tbl":
            yield Table(child, doc)


def heading_level(par):
    try:
        pPr = par._p.pPr
        sid = pPr.style if pPr is not None else ""
    except Exception:
        return 0
    m = HEADING_RE.match(sid or "")
    if m:
        return int(m.group(1))
    # style theo tên (một số file dùng custom style)
    try:
        name = par.style.name if par.style is not None else ""
    except Exception:
        return 0
    m = HEADING_RE.match(name or "")
    return int(m.group(1)) if m else 0


def table_to_md(tbl):
    rows = []
    for row in tbl.rows:
        cells = [c.text.strip().replace("\n", " ").replace("|", "\\|") for c in row.cells]
        rows.append(cells)
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    out = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * width]
    for r in rows[1:]:
        out.append("| " + " | ".join(r) + " |")
    return "\n".join(out)


def split_long(text, max_chars=config.MAX_CHARS, overlap=config.OVERLAP_CHARS):
    """Cắt câu mềm (không cắt giữa đoạn/bảng) — một khối quá dài mới bị chia."""
    if len(text) <= max_chars:
        return [text]
    sents = re.split(r"(?<=[\.\!\?\:;])\s+", text)
    out, cur = [], ""
    for s in sents:
        if not s:
            continue
        if cur and len(cur) + len(s) + 1 > max_chars:
            out.append(cur)
            tail = cur[-overlap:] if overlap else ""
            cur = (tail + " " + s).strip()
        else:
            cur = (cur + " " + s).strip() if cur else s
    if cur:
        out.append(cur)
    return out


def chunk_docx(path, doc_id=None, extra_meta=None):
    """Trả list chunk dict: text + section_no + section_title + section_path."""
    path = Path(path)
    doc = Document(str(path))
    doc_id = doc_id or path.stem

    stack = {}          # level -> (num, title)
    chunks = []
    buf = []            # list[(kind, text)] kind in {p, table}
    last_paras = []     # 2 câu dẫn gần nhất, để dán kèm bảng

    def cur_section():
        keys = sorted(stack)
        if not keys:
            return "", "", ""
        num, title = stack[keys[-1]]
        title_path = " > ".join(f"{stack[k][0]} {stack[k][1]}".strip() for k in keys)
        return num, title, title_path

    def flush():
        if not buf:
            return
        num, title, spath = cur_section()
        body_parts, tables = [], []
        for kind, text in buf:
            if kind == "table":
                tables.append(text)
            else:
                body_parts.append(text)
        body = "\n".join(body_parts).strip()
        preface = " ".join(last_paras[-2:])[:400]
        for t in tables:
            chunks.append(
                {
                    "text": f"Bảng số liệu — mục {num or '(đầu)'} {title}\n"
                    + (f'Câu dẫn ngay trước bảng: "{preface}"\n' if preface else "")
                    + t,
                    "chunk_type": "table",
                }
            )
        for piece in split_long(body) if body else []:
            if len(piece) < config.MIN_CHARS and chunks and chunks[-1]["chunk_type"] == "text":
                pass
            chunks.append({"text": piece, "chunk_type": "text"})
        for c in chunks:
            c.setdefault("section_no", num)
            c.setdefault("section_title", title)
            c.setdefault("section_path", spath)
        buf.clear()

    for blk in iter_blocks(doc):
        if isinstance(blk, Paragraph):
            text = blk.text.strip()
            if not text:
                continue
            lvl = heading_level(blk)
            if lvl and len(text) < 200:
                flush()
                for k in [k for k in stack if k >= lvl]:
                    del stack[k]
                m = NUM_RE.match(text)
                num = m.group(0).strip() if m else ""
                title = text[m.end():].strip() if m else text
                stack[lvl] = (num, title)
                last_paras = []
                continue
            if text.upper() in ("LƯU Ý:", "GHI CHÚ:", "NOTE:") or text.startswith("Lưu ý:"):
                pass
            buf.append(("p", text))
            last_paras.append(text)
        else:
            md = table_to_md(blk)
            if md:
                buf.append(("table", md))
    flush()

    # gán meta chung + số mục vào text để BM25 ăn được từ khoá heading
    out = []
    for i, c in enumerate(chunks):
        if not c["text"].strip():
            continue
        head = f"[{c['section_no']} {c['section_title']}]".strip()
        text = c["text"]
        if head and head not in text[:120]:
            text = f"{head}\n{text}"
        out.append(
            {
                "doc_id": doc_id,
                "doc_title": (extra_meta or {}).get("tieu_de", path.stem),
                "source": str(path),
                "chunk_index": len(out),
                "text": text,
                **{k: v for k, v in c.items() if k != "text"},
                **(extra_meta or {}),
            }
        )
    return out


if __name__ == "__main__":
    for f in sys.argv[1:]:
        cs = chunk_docx(f)
        print(f"{f}: {len(cs)} chunk")
        for c in cs[:3]:
            print("  -", c["section_no"], "|", c["chunk_type"], "|", c["text"][:90].replace("\n", " "))
