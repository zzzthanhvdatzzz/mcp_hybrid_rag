"""Chạy ingest như một job nền, để AI gọi được qua MCP mà không bị timeout.

Vì sao không encode ngay trong lời gọi tool: 6–10 giây mỗi chunk, một cuốn sách mất hàng
giờ. MCP client sẽ cắt kết nối từ lâu trước khi xong. Nên tool chỉ khởi động tiến trình
ingest.py (detached), trả về pid + đường dẫn log, và có tool khác để hỏi tiến độ.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOG_DIR = ROOT / "logs"
STATE = LOG_DIR / "last_ingest.json"
SUPPORTED = {".pdf", ".docx", ".md", ".markdown", ".txt"}


def allowed_roots() -> list[Path]:
    raw = os.environ.get(
        "HRAG_INGEST_ROOTS",
        f"{ROOT / 'data' / 'docs'}:{Path.home() / 'Documents'}:{Path.home() / 'Downloads'}",
    )
    return [Path(p).expanduser().resolve() for p in raw.split(":") if p.strip()]


def check_paths(paths: list[str]) -> tuple[list[Path], list[str]]:
    """Chỉ cho nạp file nằm trong thư mục được phép — AI không được đọc cả ổ đĩa."""
    roots = allowed_roots()
    ok, bad = [], []
    for raw in paths:
        p = Path(raw).expanduser()
        try:
            rp = p.resolve()
        except Exception:
            bad.append(f"{raw}: đường dẫn không hợp lệ")
            continue
        if not rp.exists():
            bad.append(f"{raw}: không tồn tại")
            continue
        if rp.suffix.lower() not in SUPPORTED:
            bad.append(f"{raw}: chỉ nhận {', '.join(sorted(SUPPORTED))}")
            continue
        if not any(str(rp).startswith(str(r) + os.sep) or rp == r for r in roots):
            bad.append(f"{raw}: nằm ngoài thư mục được phép ({', '.join(str(r) for r in roots)})")
            continue
        ok.append(rp)
    return ok, bad


def start(paths: list[str], collection: str = "", recreate: bool = False,
          data_dir: str = "") -> dict:
    files, bad = check_paths(paths)
    if not files:
        return {"ok": False, "loi": bad or ["không có file hợp lệ"]}

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    log = LOG_DIR / f"ingest_{stamp}.log"

    cmd = [sys.executable, "-u", str(ROOT / "ingest.py"), *[str(f) for f in files]]
    if recreate:
        cmd.append("--recreate")

    env = dict(os.environ)
    if collection:
        env["HRAG_COLLECTION"] = collection
    if data_dir:
        env["HRAG_DATA"] = data_dir

    with open(log, "wb") as fh:
        proc = subprocess.Popen(cmd, cwd=str(ROOT), stdout=fh, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL, env=env, start_new_session=True)

    state = {
        "pid": proc.pid,
        "log": str(log),
        "files": [str(f) for f in files],
        "collection": collection or env.get("HRAG_COLLECTION") or "kb_hybrid",
        "bat_dau": stamp,
    }
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"ok": True, "bo_qua": bad, **state,
            "ghi_chu": "Đang chạy nền. Gọi kb_ingest_status để xem tiến độ."}


def status(lines: int = 14) -> dict:
    if not STATE.exists():
        return {"ok": False, "ghi_chu": "Chưa có lần nạp nào trong phiên làm việc này."}
    state = json.loads(STATE.read_text(encoding="utf-8"))
    log = Path(state["log"])
    pid = state.get("pid")
    alive = False
    if pid:
        try:
            os.kill(pid, 0)
            alive = True
        except OSError:
            alive = False

    tail = ""
    if log.exists():
        tail = log.read_text(encoding="utf-8", errors="ignore")[-4000:]
    noise = ("Fetching", "Loading weights", "Warning:", "it/s]", "Traceback", "File \"",
             "ImportError", "^", "Exception ignored", "qdrant_client.py", "qdrant_local.py")
    kept = [ln for ln in tail.splitlines() if ln.strip() and not any(k in ln for k in noise)][-lines:]

    done = "TONG:" in tail
    return {
        "ok": True,
        "dang_chay": alive and not done,
        "xong": done,
        "collection": state.get("collection"),
        "files": state.get("files"),
        "log": state.get("log"),
        "dong_cuoi": kept,
    }
