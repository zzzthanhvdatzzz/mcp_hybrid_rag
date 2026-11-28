# Chuyển sang hệ điều hành khác / nhờ agent AI sửa

Repo này viết và kiểm chứng trên Linux. Muốn chạy nơi khác, chỉ có **bốn chỗ** khác nhau —
đừng sửa lan man, và đừng tin bản port nào chưa chạy thật.

## 1. Đường dẫn python trong venv

| | Đường dẫn |
| --- | --- |
| Linux / macOS | `.venv/bin/python` |
| Windows | `.venv\Scripts\python.exe` |

`tools/register_clients.py` đã tự xử lý (`os.name == "nt"`). Nếu bạn sửa file khác, nhớ cùng quy tắc.

## 2. torch bản CPU

Trên Linux/macOS bản CPU nằm ở index riêng:
`uv pip install torch --index-url https://download.pytorch.org/whl/cpu`

Trên Windows wheel CPU cũng lấy từ index đó (đừng để pip kéo bản CUDA ~2,5GB).
Đây là chỗ hay hỏng nhất khi port — nếu `import torch` báo lỗi CUDA/DLL, gần như chắc là sai bước này.

## 3. Đường dẫn cấu hình MCP của ứng dụng AI

| Ứng dụng | Linux | macOS | Windows |
| --- | --- | --- | --- |
| Claude Desktop | `~/.config/Claude/claude_desktop_config.json` | `~/Library/Application Support/Claude/claude_desktop_config.json` | `%APPDATA%\Claude\claude_desktop_config.json` |
| Cursor | `~/.cursor/mcp.json` | `~/.cursor/mcp.json` | `%USERPROFILE%\.cursor\mcp.json` |

`tools/register_clients.py` đã dò theo `sys.platform`/`os.name`; kiểm tra lại nếu thêm ứng dụng mới.

## 4. Chạy nền và khoá Qdrant

`setsid nohup` (Linux/macOS) không có trên Windows. Trên Windows dùng
`Start-Process -WindowStyle Hidden -RedirectStandardOutput log.txt` hoặc chỉ cần chạy foreground
vì PowerShell không cắt tiến trình khi đóng cửa sổ nếu dùng `Start-Process`.

Qdrant embedded vẫn là **một chủ một lúc** trên mọi hệ điều hành: đang nạp thì không tra được.

## Nhờ agent AI trên máy đó port hộ

Đưa cho nó đúng đoạn này:

> Repo là MCP server RAG tiếng Việt (bge-m3 + Qdrant + FastMCP), viết trên Linux. Hãy port sang
> <hệ điều hành> bằng cách sửa `setup.sh`/`install.ps1` và `tools/register_clients.py` theo bốn
> điểm trong `docs/PORTING.md`. Yêu cầu: (1) đừng đổi logic RAG trong `rag/`, (2) sau khi sửa phải
> chạy thật `bash setup.sh` hoặc `install.ps1` tới khi nó in ra câu trả lời mẫu từ kho mẫu,
> (3) chạy `python -m pytest tests/ -q` và `python test_ingest_mcp.py server.py <python>` để
> xác nhận 5 tool MCP vẫn hoạt động, (4) báo lại chính xác dòng lệnh nào đã chạy và output thật.

Nếu nó báo "xong" mà không dán output thật, coi như chưa xong.
