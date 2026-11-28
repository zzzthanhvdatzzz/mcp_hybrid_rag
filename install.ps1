# Cài trên Windows (PowerShell)
#
# CHƯA ĐƯỢC KIỂM CHỨNG trên máy Windows thật — người viết chỉ có Linux.
# Nếu lỗi, chạy từng bước bằng tay theo README, hoặc để agent AI trên máy đó sửa file này.
#
# Chạy:  powershell -ExecutionPolicy Bypass -File install.ps1

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Step($n, $text) { Write-Host "== $n/6 $text ==" -ForegroundColor Cyan }

# 1. uv
Step 1 "kiểm tra uv"
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "Chưa có uv, đang cài..."
    irm https://astral.sh/uv/install.ps1 | iex
    $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
}
uv --version

# 2. venv
Step 2 "tạo venv Python 3.11"
if (-not (Test-Path ".venv")) { uv venv .venv --python 3.11 }
$py = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { throw "Không thấy $py — kiểm tra Python 3.11 đã có trên máy" }

# 3. torch CPU
Step 3 "cài torch bản CPU"
uv pip install --python $py "torch" --index-url https://download.pytorch.org/whl/cpu

# 4. phần còn lại
Step 4 "cài thư viện"
uv pip install --python $py -r requirements.txt

# 5. kho mẫu
Step 5 "nạp kho mẫu (lần đầu tải bge-m3 ~2,2GB)"
$env:HRAG_COLLECTION = "kb_sample"
& $py ingest.py sample/docs/so-tay-kho.md

# 6. thử + đăng ký vào ứng dụng AI
Step 6 "thử truy vấn và đăng ký MCP"
& $py ask.py "nhiệt độ và độ ẩm kho là bao nhiêu" -k 2 --collection kb_sample
& $py tools\register_clients.py

Write-Host ""
Write-Host "Xong. Kiểm tra cấu hình:" -ForegroundColor Green
Write-Host "  $env:APPDATA\Claude\claude_desktop_config.json  (Claude Desktop)"
Write-Host "  $env:USERPROFILE\.cursor\mcp.json               (Cursor)"
Write-Host ""
Write-Host "Nạp thêm tài liệu:  $py ingest.py duong\dan\tai-lieu.pdf"
Write-Host "Hỏi kho:            $py ask.py ""câu hỏi"" --collection kb_sample"
