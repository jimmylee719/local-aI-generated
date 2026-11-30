#!/bin/zsh
# 關閉在 127.0.0.1:8188 執行的 ComfyUI（只會關掉用 ~/ai-studio 啟動腳本開的 ComfyUI）
PIDS=()
for pid in $(lsof -nP -t -iTCP:8188 -sTCP:LISTEN 2>/dev/null); do
  if ps -o command= -p "$pid" | grep -q "main.py --listen 127.0.0.1 --port 8188 --output-directory"; then
    PIDS+=$pid
  fi
done

if (( ${#PIDS} == 0 )); then
  echo "notrunning"; exit 0
fi

kill $PIDS
for i in {1..15}; do
  lsof -nP -t -iTCP:8188 -sTCP:LISTEN >/dev/null 2>&1 || { echo "ok"; exit 0; }
  sleep 1
done
kill -9 $PIDS 2>/dev/null
echo "ok"
