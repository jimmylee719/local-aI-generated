#!/bin/zsh
# 開啟 AI 工作室指揮台（http://127.0.0.1:8790），並在背景啟動 ComfyUI。已經開著就只打開網頁。
# 用法：zsh ~/ai-studio/scripts/studio-console.sh
# 關閉：網頁右上角「關閉整個工作室」；或直接關掉網頁，3 分鐘後（工作都做完時）自動關閉 ComfyUI 和指揮台
STUDIO="${AI_STUDIO:-$HOME/ai-studio}"
URL="http://127.0.0.1:8790"
mkdir -p "$STUDIO/logs"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
up() { curl -s -o /dev/null --max-time 2 "$URL/api/status"; }
if ! up; then
  nohup python3 -I "$STUDIO/tools/console/studio_console.py" --start-comfy --auto-close > "$STUDIO/logs/console.log" 2>&1 &
  for i in {1..20}; do up && break; sleep 0.5; done
fi
if up; then open "$URL"; echo ok; else echo "fail（看 $STUDIO/logs/console.log）"; fi
