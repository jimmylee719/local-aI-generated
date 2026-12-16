#!/bin/zsh
# 啟動 ComfyUI（只在本機 127.0.0.1 開放）
# 用法：~/ai-studio/scripts/start-comfyui.sh
# 開啟後瀏覽器進入 http://127.0.0.1:8188 ，關閉請在這個終端機按 Ctrl+C

set -e
STUDIO="${AI_STUDIO:-$HOME/ai-studio}"
# 成品資料夾：環境變數 AI_OUTPUT ＞ 控制台「⚙️ 設定」存的 settings.json ＞ 桌面「AI素材」
if [[ -z "$AI_OUTPUT" && -f "$STUDIO/settings.json" ]]; then
  AI_OUTPUT=$(/usr/bin/python3 -I -c 'import json,sys; print(json.load(open(sys.argv[1])).get("output", ""))' "$STUDIO/settings.json" 2>/dev/null)
  [[ -n "$AI_OUTPUT" ]] && export AI_OUTPUT
fi
cd "$STUDIO/comfyui"
mkdir -p "${AI_OUTPUT:-$HOME/Desktop/AI素材}/images" "${AI_OUTPUT:-$HOME/Desktop/AI素材}/videos"

# 提醒：Ollama 模型會佔用約 6GB 統一記憶體，生圖前建議先停用
if pgrep -f "ollama/llama-server" >/dev/null 2>&1; then
  echo "⚠️  偵測到 Ollama 正在載入模型（約佔 6GB 記憶體）。"
  echo "   生圖前建議先停用：在另一個終端機執行  ollama stop <模型名稱>  （用 ollama ps 查名稱）"
  echo
fi

ARGS=(
  --listen 127.0.0.1                         # 只聽本機，不對區域網路或外部開放
  --port 8188                                # 網址 http://127.0.0.1:8188
  --output-directory "${AI_OUTPUT:-$HOME/Desktop/AI素材}"  # 生成結果存到 桌面「AI素材」（images/、videos/）
  --enable-manager                           # 啟用內建的 ComfyUI Manager（官方文件：手動安裝需加此參數）
)

# 記憶體相關選項（官方文件未針對 Mac 推薦特定參數，以下依 16GB 實測結果決定）
ARGS+=(--disable-smart-memory)     # 模型用完就從記憶體卸載：避免文字編碼器與主模型同時佔用記憶體（實測開啟後大幅減少 swap）
ARGS+=(--preview-method auto)     # 生成時送出每一步的預覽圖（控制台「即時監看」用；沒裝 TAESD 時用 latent2rgb，幾乎不拖慢）
# ARGS+=(--cache-none)             # 不快取節點結果。實測在本機沒有幫助（反而更慢），預設關閉

exec "$STUDIO/comfyui/.venv/bin/python" main.py "${ARGS[@]}" "$@"
