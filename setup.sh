#!/usr/bin/env bash
# Cài đặt một lệnh: venv + torch CPU + thư viện + nạp kho mẫu + thử truy vấn.
# Chạy: bash setup.sh
set -e
cd "$(dirname "$0")"

PY=python3
command -v uv > /dev/null || { echo "Cần 'uv' (hoặc sửa script để dùng pip). Cài: curl -LsSf https://astral.sh/uv/install.sh | sh"; exit 1; }

echo "== 1/5 tạo venv Python 3.11 =="
[ -d .venv ] || uv venv .venv --python 3.11

echo "== 2/5 cài torch bản CPU (kho riêng của PyTorch) =="
uv pip install --python .venv/bin/python "torch==2.15.0+cpu" \
  --index-url https://download.pytorch.org/whl/cpu

echo "== 3/5 cài phần còn lại =="
uv pip install --python .venv/bin/python -r requirements.txt

echo "== 4/5 nạp kho mẫu (lần đầu tải bge-m3 ~2,2GB) =="
export HRAG_COLLECTION=kb_sample
.venv/bin/python ingest.py sample/docs/so-tay-kho.md

echo "== 5/6 thử truy vấn =="
.venv/bin/python ask.py "nhiệt độ và độ ẩm kho là bao nhiêu" -k 2 --collection kb_sample

echo "== 6/6 đăng ký vào ứng dụng AI có sẵn trên máy =="
.venv/bin/python tools/register_clients.py

cat <<'EOF'

──────────────────────────────────────────────
Xong. Ba việc tiếp theo:

1) Hỏi kho bằng terminal:
   .venv/bin/python ask.py "câu hỏi của bạn" --collection kb_sample

2) Nạp tài liệu của bạn (.pdf .docx .md .txt):
   .venv/bin/python ingest.py duong/dan/tai-lieu.pdf
   (đổi HRAG_COLLECTION nếu muốn kho riêng, đừng trộn nhiều chủ đề vào một kho)

3) Nối vào Hermes để trợ lý tự tra kho:
   hermes mcp add hybrid-rag \
     --command "$PWD/.venv/bin/python" \
     --env HRAG_COLLECTIONS=kb_sample \
     --connect-timeout 120 \
     --args "$PWD/server.py"
   Rồi mở phiên chat mới, kiểm tra: hermes mcp test hybrid-rag

Tốc độ thật trên CPU 4 nhân: 6–10 giây mỗi chunk (một cuốn 500 trang ≈ 3–4 tiếng).
──────────────────────────────────────────────
EOF
