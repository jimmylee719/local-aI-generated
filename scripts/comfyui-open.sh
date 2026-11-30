#!/bin/zsh
# 在背景啟動 ComfyUI（若已在執行就直接開網頁），紀錄寫到 ~/ai-studio/logs/comfyui.log
STUDIO="${AI_STUDIO:-$HOME/ai-studio}"
URL="http://127.0.0.1:8188"
mkdir -p "$STUDIO/logs"

is_up() { curl -s -o /dev/null --max-time 2 "$URL/" ; }

if ! is_up; then
  nohup "$STUDIO/scripts/start-comfyui.sh" --disable-auto-launch > "$STUDIO/logs/comfyui.log" 2>&1 &
  for i in {1..90}; do is_up && break; sleep 1; done
fi

if is_up; then
  open "$URL"
  echo "ok"
else
  echo "fail"
fi
