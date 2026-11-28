"""Tự đăng ký MCP server này vào các ứng dụng AI có sẵn trên máy.

Hỗ trợ: Claude Desktop, Cursor, và Hermes (nếu có CLI).
Không đoán bừa: chỉ ghi khi thấy thư mục cấu hình của ứng dụng đó tồn tại.
Luôn backup file cấu hình trước khi sửa.

Dùng:
  python3 tools/register_clients.py            # tự dò và đăng ký
  python3 tools/register_clients.py --dry-run  # chỉ in ra sẽ ghi gì
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = ROOT / ".venv" / "bin" / "python"
if os.name == "nt":
    PY = ROOT / ".venv" / "Scripts" / "python.exe"
SERVER = ROOT / "server.py"

ENTRY = {
    "command": str(PY),
    "args": [str(SERVER)],
    "env": {"HRAG_COLLECTIONS": os.environ.get("HRAG_COLLECTIONS", "kb_sample")},
}


def home() -> Path:
    return Path(os.environ.get("HOME") or os.environ.get("USERPROFILE") or "~").expanduser()


def claude_config() -> Path:
    h = home()
    if sys.platform == "darwin":
        return h / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA", h / "AppData/Roaming"))
        return base / "Claude" / "claude_desktop_config.json"
    # Linux: bản Claude Desktop chính thức chưa có, nhưng nhiều bản community dùng đường này
    return h / ".config" / "Claude" / "claude_desktop_config.json"


def cursor_config() -> Path:
    return home() / ".cursor" / "mcp.json"


def merge_json(path: Path, dry: bool) -> str:
    data = {}
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8") or "{}")
        except json.JSONDecodeError as exc:
            return f"BỎ QUA (JSON hỏng: {exc})"
    servers = data.setdefault("mcpServers", {})
    if servers.get("hybrid-rag") == ENTRY:
        return "đã có sẵn, không đổi"
    servers["hybrid-rag"] = ENTRY
    if dry:
        return f"sẽ ghi {path}"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        shutil.copy2(path, path.with_suffix(path.suffix + ".bak"))
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return f"đã ghi {path}"


def register_hermes(dry: bool) -> str:
    if not shutil.which("hermes"):
        return "không có CLI hermes, bỏ qua"
    # Đã cấu hình rồi thì KHÔNG ghi đè: lần cài lại sẽ âm thầm đổi env/kho của người dùng.
    try:
        cur = subprocess.run(["hermes", "mcp", "list"], capture_output=True, text=True, timeout=60)
        if "hybrid-rag" in (cur.stdout or ""):
            return "đã cấu hình sẵn trong hermes, giữ nguyên (muốn đổi thì: hermes mcp add lại)"
    except Exception:
        pass
    cmd = [
        "hermes", "mcp", "add", "hybrid-rag",
        "--command", str(PY),
        "--env", f"HRAG_COLLECTIONS={ENTRY['env']['HRAG_COLLECTIONS']}",
        "--connect-timeout", "120",
        "--args", str(SERVER),
    ]
    if dry:
        return "sẽ chạy: " + " ".join(cmd)
    r = subprocess.run("yes y | " + " ".join(f'"{c}"' for c in cmd), shell=True,
                       capture_output=True, text=True, timeout=300)
    ok = "Connected" in (r.stdout + r.stderr) or "enabled" in (r.stdout + r.stderr)
    return f"hermes: {'đã thêm' if ok else 'lỗi: ' + (r.stderr or r.stdout)[-200:]}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if not PY.exists():
        print(f"KHÔNG THẤY venv tại {PY} — chạy setup.sh trước.")
        return 1
    print(f"MCP entry: {ENTRY['command']} {ENTRY['args'][0]}")

    targets = [("Claude Desktop", claude_config()), ("Cursor", cursor_config())]
    found = False
    for name, path in targets:
        if path.exists() or path.parent.exists():
            found = True
            print(f"- {name}: {merge_json(path, args.dry_run)}")
        else:
            print(f"- {name}: không thấy {path.parent} -> bỏ qua")

    print(f"- Hermes: {register_hermes(args.dry_run)}")
    if not found:
        print("\nKhông thấy ứng dụng AI nào. Cấu hình thủ công (dán vào mcpServers):")
        print(json.dumps({"hybrid-rag": ENTRY}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
