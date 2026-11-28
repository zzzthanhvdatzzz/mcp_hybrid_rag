#!/usr/bin/env bash
# Chạy nốt mọi việc sau khi ingest xong: backfill term_text -> đo lại -> gửi Telegram.
set -u
cd "$(dirname "$0")/.." || exit 1
OUT=logs/finish_pipeline.log
: > "$OUT"
say() { echo "$(date '+%H:%M:%S') $*" | tee -a "$OUT"; }

say "=== chờ ingest xong ==="
for i in $(seq 1 720); do   # tối đa 12 tiếng
  if ! pgrep -f "ingest.py data/ck" > /dev/null 2>&1; then
    say "ingest đã xong (hoặc không còn chạy)"
    break
  fi
  sleep 60
done

grep -E "TONG:" logs/ingest_ndt.log | tail -1 | tee -a "$OUT"

say "=== backfill term_text ==="
.venv/bin/python -u tools/backfill_term_text.py 2>&1 | grep -v -E "Fetching|Loading weights|Warning:" | tee -a "$OUT"

say "=== đo lại trên kho đầy đủ (không rerank) ==="
rm -rf data_eval3 && mkdir -p data_eval3 && cp -r data/qdrant data_eval3/qdrant
HRAG_DATA=$PWD/data_eval3 HRAG_COLLECTION=kb_ck .venv/bin/python eval/eval_golden.py eval/golden_ck.json --k 5 2>&1 \
  | grep -v -E "Fetching|Loading weights|Warning:" | tee -a "$OUT"

MSGV=$(.venv/bin/python - <<'PY'
import re
t = open("logs/finish_pipeline.log", encoding="utf-8", errors="ignore").read()
tong = [l for l in t.splitlines() if "TONG:" in l]
bf = [l for l in t.splitlines() if "backfill" in l]
h = re.findall(r"hit@1 = (\d+)/(\d+)\s+hit@5 = (\d+)/(\d+)", t)
miss = t.split("trượt hoàn toàn:")[-1].strip().splitlines()[:4] if "trượt hoàn toàn:" in t else []
parts = ["Mao báo: hệ Hybrid RAG đã chạy xong đợt nạp."]
if tong: parts.append(tong[-1].strip())
if bf: parts.append("Backfill: " + "; ".join(x.strip() for x in bf))
if h:
    a,b,c,d = h[-1]
    parts.append(f"Đo lại {b} câu trên kho đầy đủ: hit@1={a}/{b}, hit@5={c}/{d}.")
if miss: parts.append("Câu còn trượt: " + ", ".join(x.strip("- ")[:60] for x in miss))
parts.append("Việc tiếp: mở session mới để Mao dùng kb_search trong chat thật.")
print(" | ".join(parts)[:1500])
PY
)
say "gửi telegram: $MSGV"
if [ -x "$HOME/send_telegram_msg.py" ] || [ -f "$HOME/send_telegram_msg.py" ]; then
  python3 "$HOME/send_telegram_msg.py" "$MSGV" | tee -a "$OUT"
else
  say "khong co ~/send_telegram_msg.py -> chi ghi log, khong gui Telegram"
fi
say "=== xong ==="
