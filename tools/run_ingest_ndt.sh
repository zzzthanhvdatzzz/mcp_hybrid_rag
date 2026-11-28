#!/usr/bin/env bash
# Nạp nốt cuốn "Nhà đầu tư thông minh" (đã có 64/1747 chunk) — chạy nền, resume được.
set -e
cd "$(dirname "$0")/.." || exit 1
mkdir -p logs
export HRAG_COLLECTION=kb_ck
exec setsid nohup .venv/bin/python -u ingest.py \
  "data/ck/Bản sao của 28. Nha dau tu thong minh (Repaired).pdf" \
  > logs/ingest_ndt.log 2>&1 < /dev/null
