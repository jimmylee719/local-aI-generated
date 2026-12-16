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
# 圖示（assets/app-icon.png，由 setup/draw_app_icon.py 畫出）
ICON="$(cd "$(dirname "$0")/.." && pwd)/assets/app-icon.png"
if [[ ! -f "$ICON" && -x "$STUDIO/comfyui/.venv/bin/python" ]]; then   # repo 不收 png，第一次安裝時現畫
  mkdir -p "${ICON:h}"
  "$STUDIO/comfyui/.venv/bin/python" -I "$(dirname "$0")/draw_app_icon.py" "$ICON" >/dev/null
fi
if [[ -f "$ICON" ]]; then
  T=$(mktemp -d); IS="$T/icon.iconset"; mkdir -p "$IS"
  for s in 16 32 128 256 512; do
    sips -z $s $s "$ICON" --out "$IS/icon_${s}x${s}.png" >/dev/null
    sips -z $((s*2)) $((s*2)) "$ICON" --out "$IS/icon_${s}x${s}@2x.png" >/dev/null
  done
  iconutil -c icns "$IS" -o "$APP/Contents/Resources/applet.icns"
  rm -rf "$T"
  rm -f "$APP/Contents/Resources/Assets.car"   # 新版 macOS 會優先用這個檔裡的預設圖示（剛產生的，不是使用者的檔）
  /usr/libexec/PlistBuddy -c "Delete :CFBundleIconName" "$APP/Contents/Info.plist" 2>/dev/null || true
  touch "$APP"; codesign --force --sign - "$APP" >/dev/null 2>&1 || true
fi
echo "完成：$APP"
