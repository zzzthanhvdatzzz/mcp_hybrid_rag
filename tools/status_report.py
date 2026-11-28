"""Báo cáo trạng thái hệ hybrid RAG, in ra JSON gọn để cron đọc.

Không làm chết tiến trình đang chạy: nếu Qdrant embedded đang bị khoá thì báo "locked"
thay vì traceback.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOG = ROOT / "logs" / "ingest_ck.log"
PY = ROOT / ".venv" / "bin" / "python"
COLLECTIONS = ["kb_hybrid", "kb_ck"]

out = {"thoi_diem": subprocess.run(["date", "+%Y-%m-%d %H:%M"], capture_output=True,
                                   text=True).stdout.strip()}

# 1. ingest còn chạy không
ps = subprocess.run(["pgrep", "-af", "ingest.py"], capture_output=True, text=True).stdout
alive = [l for l in ps.splitlines() if "ingest.py" in l and "pgrep" not in l]
out["ingest_dang_chay"] = bool(alive)
out["ingest_pid"] = alive[0].split()[0] if alive else None

# 2. log: tài liệu xong + tốc độ + dòng tiến độ cuối
if LOG.exists():
    txt = LOG.read_text(encoding="utf-8", errors="ignore")
    done = re.findall(r"^(.*\.pdf): (\d+) chunk .*\| cần nạp (\d+).*$", txt, re.M)
    rates = re.findall(r"-> (\d+) chunk trong (\d+)s \(([\d.]+)s/chunk\)", txt)
    last = re.findall(r"\.\.\. (\d+)/(\d+) chunk", txt)
    out["tai_lieu"] = [{"ten": d[0][:60], "tong_chunk": int(d[1]), "can_nap": int(d[2])} for d in done]
    out["toc_do"] = [{"chunk": int(r[0]), "giay": int(r[1]), "s_per_chunk": float(r[2])} for r in rates]
    out["tien_do_cuoi"] = {"da": int(last[-1][0]), "tong": int(last[-1][1])} if last else None
    errs = [l for l in txt.splitlines() if "Traceback" in l or "Error" in l]
    out["loi"] = errs[:3]

# 3. số vector mỗi collection (có thể bị lock)
try:
    from qdrant_client import QdrantClient

    c = QdrantClient(path=str(ROOT / "data" / "qdrant"), timeout=5)
    counts = {}
    for col in COLLECTIONS:
        try:
            counts[col] = c.count(col).count
        except Exception:
            counts[col] = "chưa có"
    out["vector"] = counts
except Exception as exc:
    out["vector"] = f"locked/không mở được: {type(exc).__name__}"

# 4. model đã tải chưa
hub = Path.home() / ".cache" / "huggingface" / "hub"
def model_size(name):
    p = hub / f"models--{name.replace('/', '--')}"
    try:
        return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
    except Exception:
        return 0

out["model"] = {
    "bge-m3_GB": round(model_size("BAAI/bge-m3") / 1e9, 2),
    "reranker_GB": round(model_size("BAAI/bge-reranker-v2-m3") / 1e9, 2),
}
out["dia_trong_GB"] = round(
    os.statvfs(str(Path.home())).f_bavail * os.statvfs(str(Path.home())).f_frsize / 1e9, 1
)
print(json.dumps(out, ensure_ascii=False, indent=1))
