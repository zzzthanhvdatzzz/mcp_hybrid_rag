# Hybrid RAG cho Mao — bge-m3 (dense + sparse) + Qdrant + MCP

Kho tri thức riêng, chạy hoàn toàn trên máy Linux này (CPU), phục vụ Mao qua MCP.
Người dùng hỏi Mao → Mao gọi `kb_search` → Qdrant trả đoạn văn kèm số mục/trang → Mao trả lời.

📄 **Báo cáo kiến trúc + hướng dẫn cài đặt đầy đủ: [`docs/BAO_CAO_KIEN_TRUC.md`](docs/BAO_CAO_KIEN_TRUC.md)**

## Cài nhanh

```bash
uv venv .venv --python 3.11
uv pip install --python .venv/bin/python -r requirements.txt
HRAG_COLLECTION=kb_ck .venv/bin/python ingest.py data/ck/*.pdf
.venv/bin/python test_mcp.py server.py .venv/bin/python
```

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
                                              MCP tool kb_search ──► Mao
```

Vì sao hybrid: dense bắt được cách diễn đạt khác nhau ("nhà đầu tư phòng vệ" ≈ "investor
defensive"), sparse/BM25 bắt chính xác thuật ngữ và mã hiệu ("VSA", "no demand", "BGE-M3",
"VDL-WKS-BL-01") — thứ mà vector thuần hay trượt.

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
