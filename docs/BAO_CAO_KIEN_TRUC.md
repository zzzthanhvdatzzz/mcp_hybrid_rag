# Báo cáo kiến trúc & hướng dẫn cài đặt — Hybrid RAG MCP Server

> Hệ thống tìm kiếm tri thức cá nhân chạy hoàn toàn trên CPU, phục vụ agent qua giao thức MCP.
> Tài liệu này mô tả kiến trúc thực tế của mã nguồn trong repo, các quyết định thiết kế kèm lý do,
> số liệu đo được, và quy trình cài đặt – vận hành – gỡ lỗi từ đầu trên một máy mới.

---

## 1. Mục tiêu & phạm vi

| Hạng mục | Nội dung |
| --- | --- |
| Bài toán | Có vài trăm đến vài nghìn trang tài liệu (DOCX nội bộ + PDF sách tiếng Việt), cần hỏi–đáp có trích dẫn mục/trang thay vì đọc lại |
| Ràng buộc | Không GPU, không server, không dịch vụ ngoài — toàn bộ chạy local trên laptop 4 nhân i7-6820HQ / 14 GB RAM |
| Đầu ra | MCP server tên `hybrid-rag` với 3 tool: `kb_search`, `kb_list_docs`, `kb_stats` |
| Phi mục tiêu | Không sinh câu trả lời bên trong server (không có LLM generator). Server chỉ *truy hồi*; phần viết câu trả lời do LLM của agent đảm nhận |

Điểm mấu chốt: **server chỉ retrieval**. Nhờ vậy tầng truy hồi đo được độc lập, thay mô hình
sinh không phải nạp lại kho, và agent vẫn kiểm soát được văn phong/định dạng câu trả lời.

---

## 2. Kiến trúc tổng thể

```
                 ┌──────────── INGEST (offline, chạy 1 lần / mỗi tài liệu) ────────────┐
  PDF  ──► pdf_chunk ──┐
  DOCX ──► chunk     ──┴──► list[chunk dict] ──► bge-m3 (một lần encode)
                                                  ├── dense  1024 chiều (cosine)
                                                  └── sparse lexical weights (băm → uint32)
                                                        │
                                                        ▼
                                   Qdrant embedded  data/qdrant
                                   collection: kb_hybrid | kb_ck
                                   named vectors: "dense" + "sparse"
                 └─────────────────────────────────────────────────────────────────────┘

                 ┌──────────────── QUERY (online, mỗi câu hỏi) ─────────────────────────┐
  câu hỏi ──► bge-m3 encode ──► với TỪNG collection:
                                   prefetch dense (50) ┐
                                   prefetch sparse (50)┴─► FusionQuery(RRF) ──► 50 điểm
                                                              │
                                            gộp các collection bằng RRF lần 2
                                                              │
                        nhánh từ khoá Latin (terms.py + MatchText trên payload term_text)
                                                              │
                                                    blend_exact: THƯỞNG điểm, không chen hàng
                                                              │
                                              (tuỳ chọn) bge-reranker-v2-m3 cross-encoder
                                                              ▼
                                        MCP tool kb_search → JSON (text + section + trang)
                 └─────────────────────────────────────────────────────────────────────┘
```

---

## 3. Bản đồ mã nguồn

| File | Vai trò |
| --- | --- |
| `rag/config.py` | Toàn bộ hằng số & biến môi trường: đường dẫn dữ liệu, tên collection, tên model, kích thước chunk (`MAX_CHARS=900`, `MIN_CHARS=220`, `OVERLAP_CHARS=120`) |
| `rag/embed.py` | Bọc `BGEM3FlagModel` + `FlagReranker`. Load lazy, có lock. `encode_docs` trả `(dense, lexical)`; `to_sparse` băm token → `(indices, values)`; `rerank` chấm cặp (query, doc) |
| `rag/store.py` | Toàn bộ Qdrant: tạo collection + payload index, `upsert_chunks` (batch 32, in tiến độ), `hybrid_search`, `hybrid_search_multi`, `merge_rrf`, `exact_term_search`, `blend_exact`, `session()` |
| `rag/chunk.py` | Chunk DOCX theo cây Heading, duyệt paragraph + table đúng thứ tự trong body |
| `rag/pdf_chunk.py` | Chunk PDF: gộp dòng thành đoạn, bỏ header/footer lặp, nhận heading bằng regex, giữ số trang |
| `rag/terms.py` | Trích thuật ngữ Latin trong câu hỏi tiếng Việt (chỉ cụm nhiều từ / viết tắt đã biết) |
| `ingest.py` | CLI nạp tài liệu, chạy tiếp được (idempotent), `--limit` để nạp thử, `--recreate` để làm lại |
| `server.py` | MCP server stdio, 3 tool, mỗi tool mở/đóng client Qdrant riêng |
| `eval/eval_golden.py` | Đo `hit@1` / `hit@k` trên bộ câu hỏi vàng, so khớp không phân biệt dấu |
| `eval/eval_rerank.py` | Đo riêng ảnh hưởng của cross-encoder, cache kết quả từng câu |
| `tools/drop_doc.py` | `--list` xem `doc_id` + số chunk; xoá theo `doc_id` |
| `tools/backfill_term_text.py` | Bơm `term_text` cho point cũ bằng `set_payload` (không encode lại) |
| `tools/status_report.py` | Báo cáo tiến độ ingest/eval qua Telegram |
| `test_mcp.py` | Client stdio: liệt kê tool **và** gọi thật một truy vấn |

---

## 4. Luồng ingest

1. `doc_id = sha1(nội dung file)[:16]` → cùng một file luôn cùng `doc_id`, nạp lại không sinh bản trùng.
2. Cắt chunk theo loại file:
   - **DOCX**: đi theo cây Heading, mỗi chunk mang `section_no`, `section_title`, `chunk_type` (`text` hoặc `table`).
   - **PDF**: dòng → đoạn (nối khi dòng trước kết thúc bằng dấu câu và dòng sau viết hoa, buffer > 200 ký tự);
     bỏ header/footer (dòng < 90 ký tự có dạng "che số" lặp ≥ 4 lần); heading phải ≤ 95 ký tự, không chứa
     `[`/`]`, không kết thúc bằng `.`; gộp đoạn tới ~`MAX_CHARS`, cắt cứng câu quá dài (sách OCR hỏng có "câu" 1800 ký tự).
3. Mỗi chunk được encode **một lần** ra cả dense và sparse.
4. `point_id = uuid5(doc_id + "#" + chunk_index)` → upsert idempotent, đứt giữa đường chạy lại là tiếp được
   (`existing_ids(doc_id)` để biết chunk nào đã có).
5. Payload của point: `doc_id`, `doc_title`, `source`, `section_no`, `section_title`, `chunk_type`, `page`,
   `chunk_index`, `text`, và `term_text` (bản sao text để tra `MatchText`).

---

## 5. Luồng truy vấn

```
kb_search(query, top_k, rerank, doc_ids, collection)
  └─ store.session()                      # mở Qdrant, đóng ngay khi xong
     └─ hybrid_search_multi(query, limit = max(top_k*4, 20))
        ├─ với mỗi collection: hybrid_search()   # dense 50 + sparse 50 → FusionQuery(RRF) → 50
        ├─ merge_rrf([...], limit=50)            # score = Σ 1/(60 + rank) — RRF lần 2
        ├─ exact_term_search() trên từng collection  # MatchText trên term_text
        └─ blend_exact(hybrid, exact)            # thưởng điểm, không đảo thứ tự hybrid
     └─ _fmt(points, rerank_query=nếu rerank, top_k)
```

`_fmt` trả JSON gọn: `score`, `doc`, `section`, `section_title`, `type`, `text` — đủ để agent trích dẫn
"Chương 3, mục 3.2" thay vì trả lời trôi nổi.

### 5.1 Ba tầng xếp hạng và lý do tồn tại

| Tầng | Giải quyết | Không có thì hỏng ở đâu |
| --- | --- | --- |
| Dense (bge-m3, 1024d) | Diễn đạt khác nhau: "nhà đầu tư phòng vệ" ≈ "defensive investor" | Trượt khi câu hỏi dùng từ khác sách |
| Sparse (lexical weights của bge-m3) | Thuật ngữ, mã hiệu: `VSA`, `no demand`, `BOS`, `VDL-WKS-BL-01` | Dense coi mã hiệu là nhiễu |
| Nhánh từ khoá Latin (`MatchText`) | Cụm tiếng Anh nằm trong câu tiếng Việt mà cả hai nhánh trên đều bỏ sót | Đo được: một số câu hit@k âm thầm trượt |
| Cross-encoder (tuỳ chọn) | Đảo lại thứ tự top-1 cho đúng | Đắt: 125–182 s/câu trên 4 nhân CPU |

### 5.2 Vì sao nhánh từ khoá chỉ *thưởng điểm* mà không chen hàng

Nếu đưa danh sách keyword vào `merge_rrf` như nguồn thứ ba ngang hàng, điểm tổng hợp của nó
cao hơn điểm hybrid thật và top-1 sụp: đo được **hit@1 8/12 → 6/12**. Cách đúng (`blend_exact`):

- điểm hybrid giữ nguyên `1/(60+rank)`;
- nếu chunk đó **cũng** khớp keyword: cộng `0.6/(60+rank_keyword)`;
- chunk chỉ có ở nhánh keyword: thêm vào với `0.25/(60+rank)` — nằm dưới đầu bảng hybrid nhưng vẫn cứu được ca trượt.

Kết quả đo lại trên cùng 12 câu: **hit@1 9/12, hit@5 12/12**, và thuật ngữ trước đó trượt nay lên top-1.
Hai trọng số `HRAG_EXACT_BOOST` / `HRAG_EXACT_APPEND` đặt về 0 để tái lập baseline thuần hybrid.

Nhánh này chỉ kích hoạt với **thuật ngữ mạnh**: cụm có dấu cách, hoặc viết tắt trong `KNOWN_TERMS`.
Một từ đơn như "dow" khớp hàng trăm chunk và phá thứ hạng.

---

## 6. Các quyết định thiết kế quan trọng

1. **Một lần encode ra hai vector.** `return_dense=True, return_sparse=True, return_colbert_vecs=False`.
   Bỏ ColBERT: nó làm lại việc của reranker với chi phí lưu trữ gấp hàng chục lần.
2. **Named vectors + `FusionQuery(RRF)`.** RRF không cần chuẩn hoá điểm giữa hai không gian điểm khác nhau.
3. **Một tool cho mọi kho, không phải một tool mỗi collection.** `kb_search` có tham số `collection`;
   để trống thì chạy trên mọi collection trong `HRAG_COLLECTIONS` rồi gộp bằng RRF lần hai.
   `kb_stats`/`kb_list_docs` lặp cùng danh sách đó — nếu không, sách có trong kho nhưng vô hình với agent.
4. **Tách collection theo ngữ liệu** (`kb_hybrid` tài liệu nội bộ, `kb_ck` sách chứng khoán). Trộn đặc tả
   kỹ thuật với sách đầu tư làm cả hai truy vấn tệ đi.
5. **Qdrant embedded nhưng mở/đóng client theo từng tool call** (`store.session()`), không cache client
   ở module level. Embedded storage là file lock một chủ: nếu server giữ khoá suốt vòng đời process thì
   không ingest/eval được khi server đang chạy. Mở theo phiên thì ingest và eval chạy bất cứ lúc nào.
6. **Point id tất định** (`uuid5`) → nạp lại không nhân đôi dữ liệu; ingest dài hàng giờ có thể dừng/tiếp.
7. **Model load lazy + lock** → server khởi động nhanh, tiến trình chỉ đọc metadata không tốn 2 GB RAM.

---

## 7. Số liệu đo được (thật, không ước lượng)

| Hạng mục | Số đo |
| --- | --- |
| Encode khi ingest (CPU 4 nhân, fp32, chunk ~800 ký tự) | 6,2 – 10,7 s/chunk |
| Encode 1 truy vấn | ~0,5 s |
| Kho `kb_ck` sau khi nạp | 2.742 vector / 4 tài liệu |
| Sách 515 trang | 1.747 chunk |
| Wyckoff VSA VPA | 729 chunk |
| Nến Nhật | 231 chunk |
| Lý thuyết Dow | 35 chunk |
| hit@1 hybrid thuần | 8/12 |
| hit@1 hybrid + nhánh từ khoá | 9/12 |
| hit@5 hybrid + nhánh từ khoá | 12/12 |
| hit@1 khi bật reranker (10 ứng viên) | 12/12, ~125–182 s/câu |

Quy tắc lập kế hoạch: **một cuốn 500 trang ≈ 1.700 chunk ≈ 3–5 giờ ingest**. Ước lượng theo số chunk
trước khi hứa với ai, và luôn lấy tốc độ từ log thật của lần chạy.

---

## 8. Cài đặt từ đầu trên máy mới

### 8.1 Yêu cầu

- Linux hoặc macOS, Python 3.11
- `uv` (khuyến nghị) hoặc `venv` + `pip`
- RAM trống ≥ 4 GB (bge-m3 fp32 ~2,2 GB; bật reranker thêm ~2,2 GB)
- Đĩa: ~3 GB model + ~1 GB/1.000 chunk

### 8.2 Cài đặt

```bash
git clone <repo-url> hybrid-rag-mcp
cd hybrid-rag-mcp

# 1) Môi trường
uv venv .venv --python 3.11
uv pip install --python .venv/bin/python -r requirements.txt
# (không có uv: python3.11 -m venv .venv && .venv/bin/pip install -r requirements.txt)

# 2) Tải model (~2,2 GB, lần chạy đầu tự tải vào ~/.cache/huggingface)
.venv/bin/python -c "from FlagEmbedding import BGEM3FlagModel; BGEM3FlagModel('BAAI/bge-m3')"
# tuỳ chọn reranker (~2,2 GB nữa):
.venv/bin/python -c "from FlagEmbedding import FlagReranker; FlagReranker('BAAI/bge-reranker-v2-m3')"
```

> Nếu cần đổi chỗ chứa model: `export HF_HOME=/đường/dẫn` **trước khi** chạy bất kỳ lệnh Python nào.
> `huggingface_hub` đọc biến này lúc import; set muộn sẽ tải lại nguyên 2,2 GB vào chỗ khác.

### 8.3 Nạp dữ liệu

```bash
mkdir -p data/ck data/docs

# nạp thử 64 chunk đầu để kiểm tra pipeline
HRAG_COLLECTION=kb_ck .venv/bin/python ingest.py data/ck/sach.pdf --limit 64

# nạp thật — chạy detached để sống qua phiên chat
setsid nohup env HRAG_COLLECTION=kb_ck .venv/bin/python -u ingest.py data/ck/*.pdf \
  > logs/ingest_ck.log 2>&1 < /dev/null &

tail -f logs/ingest_ck.log          # xem tiến độ, log in "… N/M chunk" mỗi batch 32
HRAG_COLLECTION=kb_ck .venv/bin/python tools/drop_doc.py --list   # kiểm tra đã vào kho
```

> Ingest dùng `get_client()` (cache), nên **không chạy hai lệnh ingest cùng lúc trên cùng `HRAG_DATA`**:
> Qdrant embedded báo `AlreadyLocked`. Cần song song thật thì mỗi job một bản copy hoặc dùng Qdrant server.

### 8.4 Nối vào agent qua MCP

Thêm vào cấu hình MCP của agent (`~/.hermes/config.yaml` với Hermes):

```yaml
mcp_servers:
  hybrid-rag:
    command: /đường/dẫn/hybrid-rag-mcp/.venv/bin/python
    args:
      - /đường/dẫn/hybrid-rag-mcp/server.py
    connect_timeout: 120.0
    enabled: true
```

`connect_timeout` cao là có chủ đích: lần gọi đầu phải nạp bge-m3 vào RAM.

### 8.5 Kiểm tra

```bash
# 1) server chạy được và trả payload thật (không chỉ liệt kê tool)
.venv/bin/python test_mcp.py server.py .venv/bin/python

# 2) đo truy hồi trên bộ câu hỏi vàng
HRAG_COLLECTION=kb_ck .venv/bin/python eval/eval_golden.py eval/golden_ck.json --k 5
HRAG_COLLECTION=kb_ck .venv/bin/python eval/eval_golden.py eval/golden_ck.json --k 5 --rerank
```

Tool MCP chỉ được nạp lúc agent khởi động → sau khi thêm/sửa server phải **mở phiên mới**.

---

## 9. Vận hành

### 9.1 Biến môi trường

| Biến | Mặc định | Ý nghĩa |
| --- | --- | --- |
| `HRAG_COLLECTION` | `kb_hybrid` | Collection đích khi ingest/eval |
| `HRAG_DATA` | `./data` | Thư mục chứa `qdrant/` và tài liệu nguồn |
| `HRAG_QDRANT_URL` | (trống) | Đặt để dùng Qdrant server mode thay vì embedded |
| `HRAG_COLLECTIONS` | `kb_hybrid,kb_ck` | Danh sách kho mà server tra khi `collection` để trống |
| `HRAG_EMBED_MODEL` | `BAAI/bge-m3` | Đổi model nhúng |
| `HRAG_RERANK_MODEL` | `BAAI/bge-reranker-v2-m3` | Đổi model rerank |
| `HRAG_EXACT_BOOST` | `0.6` | Trọng số thưởng cho chunk khớp thuật ngữ |
| `HRAG_EXACT_APPEND` | `0.25` | Trọng số cho chunk chỉ có ở nhánh từ khoá (đặt 0 = tắt) |

### 9.2 Gỡ lỗi thường gặp

| Triệu chứng | Nguyên nhân | Xử lý |
| --- | --- | --- |
| `ModuleNotFoundError: mcp.server.fastmcp` | Cài `mcp>=2` | `uv pip install "mcp<2"` — repo ghim `1.30.0` |
| `AlreadyLocked` | Hai tiến trình mở cùng `data/qdrant` | Đóng tiến trình kia; hoặc `HRAG_QDRANT_URL`; hoặc copy `data/` cho job thứ hai |
| Tải lại model 2,2 GB | `HF_HOME` set sau khi import | Export `HF_HOME` trước khi chạy Python |
| Ingest "treo" | Output bị pipe qua `grep`/`tail` (đệm 4 KB) | Xem file log; chạy với `python -u` |
| Truy vấn thuật ngữ Latin trượt | Point cũ thiếu `term_text` | `.venv/bin/python tools/backfill_term_text.py` |
| Chunk trùng / kết quả lạ | Còn bản nạp dở của cùng sách | `tools/drop_doc.py --list` (in đủ), rồi `drop_doc.py <doc_id>` |
| Tool không xuất hiện trong agent | Tool chỉ nạp lúc khởi động | Mở phiên mới |

---

## 10. Hạn chế & hướng phát triển

- **Tốc độ encode trên CPU là nút cổ chai của cả dự án.** Chuyển sang ONNX/int8 hoặc GPU là cải thiện lớn nhất;
  đổi sang Qdrant server phải nạp lại toàn bộ (embedded là Python/SQLite, server là Rust).
- **Chất lượng PDF scan phụ thuộc text layer.** Sách "Repaired" còn nhiễu OCR; truy hồi vẫn chạy nhưng
  không nên hứa văn bản sạch.
- **Reranker đắt** → để mặc định tắt, bật cho câu hỏi cần số liệu quan trọng.
- Hướng mở rộng: thêm filter theo `doc_id`/`page` ở tầng tool, chunk theo bảng biểu riêng, cache embedding
  theo hash nội dung chunk để nạp lại sách chỉ sửa vài trang.
