# Hybrid RAG cho Mao — bge-m3 (dense + sparse) + Qdrant + MCP

Kho tri thức riêng, chạy hoàn toàn trên máy Linux này (CPU), phục vụ Mao qua MCP.
Đạt hỏi Mao → Mao gọi `kb_search` → Qdrant trả đoạn văn kèm số mục/trang → Mao trả lời.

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
| encode khi ingest | 9,99 s/chunk (CPU 4 nhân, fp32, text ~800 ký tự) |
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
