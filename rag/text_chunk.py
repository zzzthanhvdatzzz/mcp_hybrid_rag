"""Cắt file văn bản thuần (.md / .txt) — dùng cho kho mẫu và tài liệu dạng ghi chú.

Markdown: heading '#' là mốc mục. Text thường: cắt theo đoạn trống, gom tới ~MAX_CHARS.
"""
import re
from pathlib import Path

from . import config

HEAD_RE = re.compile(r"^(#{1,4})\s+(.{1,120})$")


def chunk_text_file(path, doc_id=None, extra_meta=None, max_chars=None):
    path = Path(path)
    doc_id = doc_id or path.stem
    max_chars = max_chars or config.MAX_CHARS
    raw = path.read_text(encoding="utf-8", errors="ignore")

    chunks, buf, buf_len = [], [], 0
    head_path = []

    def flush():
        nonlocal buf, buf_len
        text = "\n".join(buf).strip()
        if len(text) >= 40:
            prefix = " > ".join(head_path[-3:]) if head_path else ""
            chunks.append(
                {
                    "doc_id": doc_id,
                    "doc_title": (extra_meta or {}).get("tieu_de", path.stem),
                    "source": str(path),
                    "chunk_index": len(chunks),
                    "chunk_type": "text",
                    "section_no": "",
                    "section_title": head_path[-1] if head_path else "",
                    "section_path": prefix,
                    "page": 0,
                    "text": f"[{prefix}]\n{text}" if prefix else text,
                    **(extra_meta or {}),
                }
            )
        buf, buf_len = [], 0

    for line in raw.splitlines():
        m = HEAD_RE.match(line.strip())
        if m:
            flush()
            level = len(m.group(1))
            title = m.group(2).strip()
            head_path[:] = head_path[: level - 1] + [title]
            continue
        if not line.strip():
            flush()
            continue
        # đoạn quá dài: cắt theo câu
        if len(line) > max_chars * 1.5:
            for s in re.split(r"(?<=[\.\!\?])\s+", line):
                while len(s) > max_chars:
                    if buf:
                        flush()
                    buf.append(s[:max_chars])
                    buf_len = max_chars
                    flush()
                    s = s[max_chars:]
                if not s:
                    continue
                if buf and buf_len + len(s) > max_chars:
                    flush()
                buf.append(s)
                buf_len += len(s)
            continue
        if buf and buf_len + len(line) > max_chars:
            flush()
        buf.append(line)
        buf_len += len(line)
    flush()
    for i, c in enumerate(chunks):
        c["chunk_index"] = i
    return chunks
