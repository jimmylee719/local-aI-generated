#!/bin/zsh
# 建立「AI 工作室.app」：雙擊就開啟本機控制台（http://127.0.0.1:8790）並在背景啟動 ComfyUI。
# 用法（專案根目錄）：zsh setup/make-console-app.sh
# 產生在 ~/ai-studio/AI 工作室.app；可以拖到 Dock 或「應用程式」。不需要 sudo。
set -e
STUDIO="${AI_STUDIO:-$HOME/ai-studio}"
APP="$STUDIO/AI 工作室.app"
[[ -e "$APP" ]] && { echo "已經有 $APP（要重做請先自己把它移到垃圾桶）"; exit 0; }
cat > /tmp/ai-studio-app.$$.applescript <<'AS'
set r to do shell script "zsh \"$HOME/ai-studio/scripts/studio-console.sh\""
if r does not start with "ok" then display dialog "AI 工作室沒有開成功：" & r buttons {"好"}
AS
osacompile -o "$APP" /tmp/ai-studio-app.$$.applescript
rm -f /tmp/ai-studio-app.$$.applescript
echo "完成：$APP"
