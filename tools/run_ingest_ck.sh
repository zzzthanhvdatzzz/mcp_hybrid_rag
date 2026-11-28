#!/usr/bin/env bash
# Chạy ingest sách chứng khoán ở nền, tách khỏi session chat (setsid + nohup).
set -e
cd "$(dirname "$0")/.." || exit 1
mkdir -p logs
export HRAG_COLLECTION=kb_ck
exec setsid nohup .venv/bin/python -u ingest.py \
  "data/ck/Bản sao của 42. LÝ THUYẾT DOW.pdf" \
  "data/ck/Bản sao của 44. Hệ thống kỹ thuật mô hình Nến Nhật.pdf" \
  "data/ck/Bản sao của 49. Phương pháp Wyckoff - VSA - VPA. Full.pdf" \
  > logs/ingest_ck.log 2>&1 < /dev/null
