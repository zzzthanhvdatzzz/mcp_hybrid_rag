# Hybrid RAG — bge-m3 (dense + sparse) + Qdrant + MCP

Kho tri thức cục bộ, chạy trên CPU, phục vụ trợ lý AI qua MCP.
Người dùng hỏi → trợ lý gọi `kb_search` → Qdrant trả đoạn văn kèm số mục/trang → trợ lý trả lời.

📄 **Báo cáo kiến trúc + hướng dẫn cài đặt đầy đủ: [`docs/BAO_CAO_KIEN_TRUC.md`](docs/BAO_CAO_KIEN_TRUC.md)**

## Cài nhanh

```bash
git clone https://github.com/zzzthanhvdatzzz/mcp_hybrid_rag.git
cd mcp_hybrid_rag
bash setup.sh
```

`setup.sh` làm hết: tạo venv, cài torch CPU + thư viện, nạp kho mẫu (9 chunk, ~1 phút), rồi
chạy thử một câu hỏi để bạn thấy kết quả ngay. Sau đó:

```bash
.venv/bin/python ask.py "câu hỏi của bạn"          # hỏi kho từ terminal
.venv/bin/python ingest.py duong/dan/tai-lieu.pdf  # nạp tài liệu của bạn
```

Nối vào Hermes để trợ lý tự tra kho (đường dẫn tuyệt đối của **venv trên máy bạn**):

```bash
hermes mcp add hybrid-rag \
  --command "$PWD/.venv/bin/python" \
  --connect-timeout 120 \
  --args "$PWD/server.py"
```

Mở phiên chat mới để Hermes nạp tool. Kiểm tra: `hermes mcp test hybrid-rag`.

### Windows

```powershell
powershell -ExecutionPolicy Bypass -File install.ps1
```

Bản này **chưa được kiểm chứng trên Windows thật** (người viết chỉ có Linux). Nếu lỗi, xem
`docs/PORTING.md` — trong đó liệt kê đúng bốn chỗ khác nhau giữa các hệ điều hành, và đoạn
prompt để nhờ agent AI trên máy đó port hộ rồi tự kiểm chứng.

### Cài tay (nếu không dùng setup.sh)

```bash
uv venv .venv --python 3.11
# torch bản CPU phải cài riêng (xem ghi chú trong requirements.txt)
uv pip install --python .venv/bin/python torch==2.15.0+cpu \
    --index-url https://download.pytorch.org/whl/cpu
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python ingest.py sample/docs/so-tay-kho.md
.venv/bin/python ask.py "nhiệt độ kho là bao nhiêu"
```

## Mang sang máy khác / thêm dữ liệu của riêng bạn

Cài MCP server **không** mang theo dữ liệu — `data/`, `logs/`, `.venv/` đều nằm trong
`.gitignore`. Người clone về có code, không có kho. Ba bước để có kho riêng:

1. **Bỏ tài liệu vào đâu cũng được** (`data/docs/` cho gọn) — hỗ trợ `.pdf` và `.docx`.
2. **Nạp**: `.venv/bin/python ingest.py data/docs/*.pdf data/docs/*.docx`
   - Lần đầu sẽ tải `bge-m3` (~2,2GB) về `~/.cache/huggingface`.
   - Trên CPU 4 nhân, tốc độ thật là **6–10 giây mỗi chunk**; một cuốn 500 trang
     (~1.700 chunk) mất khoảng 3–4 tiếng. Chạy nền: `setsid nohup ... > logs/x.log 2>&1 &`.
   - Nạp lại an toàn: chunk đã có thì bỏ qua (id = `uuid5(doc_id#chunk_index)`).
3. **Tách kho theo chủ đề** bằng biến môi trường, đừng trộn:
   `HRAG_COLLECTION=kb_cuatoi .venv/bin/python ingest.py ...`
   rồi khai báo cho server: `--env HRAG_COLLECTIONS=kb_cuatoi,kb_khac`.

Đo chất lượng trên dữ liệu của mình bằng bộ câu hỏi vàng:

```bash
cp eval/golden_ck.json eval/golden_mine.json   # sửa câu hỏi + từ khoá theo tài liệu của bạn
HRAG_COLLECTION=kb_cuatoi .venv/bin/python eval/eval_golden.py eval/golden_mine.json --k 5
```

## Cài xong là AI trả lời trực tiếp (không qua web)

`setup.sh` bước cuối tự gọi `tools/register_clients.py`, script này dò các ứng dụng AI có sẵn
và **ghi thẳng cấu hình MCP** vào chúng (có backup `.bak` trước khi sửa):

| Ứng dụng | File cấu hình được ghi | Ghi chú |
| --- | --- | --- |
| Claude Desktop (macOS/Windows) | `claude_desktop_config.json` | Khởi động lại app, tool hiện trong hội thoại |
| Cursor | `~/.cursor/mcp.json` | Bật trong Settings → MCP |
| Hermes CLI | `hermes mcp add hybrid-rag` | Có sẵn thì không ghi đè cấu hình cũ |
| Khác | in ra khối JSON để dán vào `mcpServers` | Cline, Continue, Zed… |

Điều kiện để "AI trả lời trực tiếp" là ứng dụng đó **hỗ trợ MCP local**. Claude Desktop, Cursor,
Cline, Hermes thì có. **ChatGPT bản web và app thường thì không** — nó không đọc được dữ liệu
trên máy bạn, nên đừng hứa với người dùng điều đó.

Kiểm tra sau khi cài: `hermes mcp test hybrid-rag`, hoặc trong Claude Desktop mở hội thoại mới
và hỏi một câu về kho mẫu ("nhiệt độ kho là bao nhiêu").

**Về người không rành máy tính:** họ vẫn phải mở terminal một lần để chạy `bash setup.sh`, và
máy cần `uv` (script báo cách cài nếu thiếu). Chưa có bản cài bằng cú nhấp chuột — muốn thế phải
đóng gói Python + model vào một app, cỡ 2–3GB, là việc riêng.

## Ai đọc được kho của ai

Mặc định **mỗi người chỉ đọc được kho trên máy mình**, và điều đó có được nhờ kiến trúc chứ
không nhờ cấu hình:

- Dữ liệu là file trong `data/qdrant` trên đĩa máy đó. Qdrant chạy **embedded** (không mở cổng
  mạng nào), giống một file SQLite.
- Server MCP nói với trợ lý qua **stdio** — tiến trình con trên cùng máy, không qua Internet.
- Repo không chứa dữ liệu (`data/` nằm trong `.gitignore`). Clone về là code rỗng.

Ba thứ phá vỡ sự tách biệt này, đừng làm:

1. Đặt `HRAG_QDRANT_URL` trỏ tới một Qdrant dùng chung hoặc public.
2. Mở server MCP ra mạng (HTTP/SSE) cho người khác gọi.
3. Máy nhiều người dùng chung một tài khoản Linux — khi đó `chmod 700 data` cho thư mục kho.

**Chỗ rò rỉ còn lại không nằm ở RAG:** dữ liệu không rời máy, nhưng các đoạn văn lấy ra được
gửi cho model đang trả lời. Dùng model cloud (OpenAI, DeepSeek…) nghĩa là nội dung tài liệu
đã đi ra ngoài. Muốn kín hoàn toàn thì chạy LLM local (Ollama) — RAG local + LLM local.

## Dùng chung cho nhiều người

Code này dùng được cho nhiều người, nhưng **mỗi người một kho riêng, chạy trên máy riêng** —
đó là cách nó được thiết kế và đã kiểm chứng. Muốn một chỗ phục vụ nhiều người cùng lúc thì
phải đổi ba thứ, đừng chỉ mở cổng ra Internet:

| | Một người (hiện tại) | Nhiều người dùng chung |
| --- | --- | --- |
| Qdrant | embedded, khoá file một chủ | chạy Qdrant server (`HRAG_QDRANT_URL`) |
| Dữ liệu | một collection | mỗi người/nhóm một collection + filter ACL |
| Bảo mật | không cần | xác thực ở tầng API, không mở MCP ra ngoài |
| Model | nạp trong tiến trình | một service embed dùng chung, tránh nạp 2,2GB mỗi client |

Lưu ý thật: Qdrant embedded và Qdrant server dùng định dạng lưu **khác nhau**, chuyển sang
server mode nghĩa là phải nạp lại toàn bộ kho. Tính bằng 6–10 giây mỗi chunk.

Bản quyền: MIT (xem `LICENSE`) — dùng, sửa, bán lại đều được, giữ nguyên dòng bản quyền.


## 5 tool MCP

| tool | việc |
| --- | --- |
| `kb_search` | hybrid search, tham số `collection`, `rerank`, `top_k`, `doc_ids` |
| `kb_list_docs` | liệt kê tài liệu + số chunk mỗi tài liệu |
| `kb_stats` | số vector từng kho |
| `kb_ingest` | nạp thêm .pdf/.docx/.md/.txt, chạy nền, trả pid + log |
| `kb_ingest_status` | tiến độ lần nạp gần nhất |

`kb_ingest` **chỉ nhận file trong thư mục được phép** (`data/docs`, `~/Documents`, `~/Downloads`;
đổi bằng `HRAG_INGEST_ROOTS`). AI không đọc được cả ổ đĩa, và cũng không tự tải file từ Internet —
nó chỉ nạp được thứ đã có trên máy.

Vì encode mất 6–10 giây/chunk, tool trả về ngay chứ không chờ; AI phải gọi `kb_ingest_status`
để hỏi tiến độ. Trong lúc nạp, `kb_search` có thể báo kho đang bận (Qdrant embedded một chủ).

## Kiến trúc

```
PDF/DOCX ──► chunker ──► bge-m3 (1 lần encode)
                          ├─ dense 1024d  ──┐
                          └─ sparse (lexical weights) ──┤
                                                         ▼
                                  Qdrant collection: named vectors "dense" + "sparse"
                                                         │
                            query ──► prefetch dense (50) + prefetch sparse (50)
                                        └─ FusionQuery(RRF) ──► top 20
                                                         │
                                        (tuỳ chọn) bge-reranker-v2-m3 ──► top 5
                                                         ▼
                                              MCP tool kb_search ──► trợ lý AI
```

Vì sao hybrid: dense bắt được cách diễn đạt khác nhau ("nhà đầu tư phòng vệ" ≈ "investor
defensive"), sparse/BM25 bắt chính xác thuật ngữ và mã hiệu ("VSA", "no demand", "BGE-M3",
"ISO-9001") — thứ mà vector thuần hay trượt.

## Lệnh thường dùng

```bash
cd ~/hybrid-rag-mcp
source .venv/bin/activate          # hoặc gọi .venv/bin/python trực tiếp

# nạp tài liệu (chạy tiếp được: chunk đã có thì bỏ qua)
HRAG_COLLECTION=kb_ck .venv/bin/python ingest.py data/ck/*.pdf

# nạp thử 64 chunk đầu
.venv/bin/python ingest.py file.pdf --limit 64

# xem kho có gì
HRAG_COLLECTION=kb_ck .venv/bin/python tools/drop_doc.py --list

# xoá một tài liệu
HRAG_COLLECTION=kb_ck .venv/bin/python tools/drop_doc.py <doc_id>

# đo retrieval trên bộ câu hỏi vàng
HRAG_COLLECTION=kb_ck .venv/bin/python eval/eval_golden.py eval/golden_ck.json --k 5
HRAG_COLLECTION=kb_ck .venv/bin/python eval/eval_golden.py eval/golden_ck.json --rerank
```

## Biến môi trường

| biến | mặc định | ý nghĩa |
| --- | --- | --- |
| `HRAG_COLLECTION` | `kb_hybrid` | tên collection Qdrant |
| `HRAG_DATA` | `./data` | thư mục chứa qdrant + docs |
| `HRAG_QDRANT_URL` | (trống) | đặt để dùng Qdrant server mode thay vì embedded |

## Đã đo được (thật, không ước lượng)

| việc | số |
| --- | --- |
| encode khi ingest | 6,2–10,7 s/chunk (CPU 4 nhân, fp32, text ~800 ký tự) |
| kb_ck sau khi nạp đủ | 2.742 vector (4 tài liệu) |
| hit@1 hybrid thuần | 8/12 |
| hit@1 hybrid + nhánh từ khoá | 9/12 |
| hit@5 hybrid + nhánh từ khoá | 12/12 |
| hit@1 khi bật reranker | 12/12 (đắt: ~154 s/câu khi máy bận) |
| encode 1 truy vấn | ~0,5 s |
| cuốn 515 trang | 1.747 chunk |
| Lý thuyết Dow | 35 chunk |
| Nến Nhật | 231 chunk |
| Wyckoff VSA VPA | 729 chunk |

## Cảnh báo đã gặp thật

- **Qdrant embedded là file lock một chủ.** Không mở script thứ hai khi đang ingest/serve;
  dùng `HRAG_QDRANT_URL` nếu cần hai tiến trình cùng lúc.
- **Đừng set `HF_HOME` sau khi đã import FlagEmbedding/qdrant_client** — huggingface_hub đọc
  biến lúc import; set muộn sẽ tải lại model 2,2GB vào chỗ khác.
- **mcp>=2 đổi `FastMCP` thành `MCPServer`**; dự án này ghim `mcp<2`.
- **MCP tool chỉ nạp lúc agent khởi động** — thêm/sửa server phải mở session mới.

## Nhánh tìm chính xác thuật ngữ Latin

`rag/terms.py` trích cụm Latin trong câu hỏi; `store.exact_term_search` tra `MatchText` trên
payload `term_text`; `store.blend_exact` chỉ **thưởng điểm** cho chunk đã có trong kết quả hybrid
và thêm chunk khớp muộn xuống dưới. Chỉ kích hoạt với cụm nhiều từ hoặc viết tắt trong `KNOWN_TERMS`
— một từ đơn như "dow" khớp tràn lan và làm hỏng thứ tự (đo được: hit@1 tụt 8/12 → 6/12).

Chunk cũ thiếu `term_text` thì chạy `tools/backfill_term_text.py` (set_payload, không encode lại).
