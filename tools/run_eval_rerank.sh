#!/usr/bin/env bash
# Đo reranker trên bản sao kho (không tranh khoá với ingest đang chạy).
set -e
cd /home/thanhdat/hybrid-rag-mcp
mkdir -p logs
rm -rf data_eval2
mkdir -p data_eval2
cp -r data/qdrant data_eval2/qdrant
export HRAG_DATA=$PWD/data_eval2
export HRAG_COLLECTION=kb_ck
exec setsid nohup .venv/bin/python -u eval/eval_rerank.py eval/golden_ck.json \
  > logs/eval_rerank.log 2>&1 < /dev/null
