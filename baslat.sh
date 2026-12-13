#!/bin/zsh
# Fabrika'yı başlatır: http://127.0.0.1:8800
cd "$(dirname "$0")"
( sleep 2 && open "http://127.0.0.1:8800" ) &
# caffeinate: üretim/senaryo sürerken Mac uykuya geçmesin (uykuda çağrılar donuyor)
exec caffeinate -i .venv/bin/uvicorn sunucu:app --host 127.0.0.1 --port 8800
