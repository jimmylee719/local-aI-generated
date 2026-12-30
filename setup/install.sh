#!/bin/zsh
# 本機 AI 影音工具包：一鍵安裝（Apple Silicon Mac，16GB 以上統一記憶體）
#
# 用法（在專案根目錄）：
#   zsh setup/install.sh            # 安裝軟體環境（不含模型，約 3GB）
#   zsh setup/install.sh --check    # 只檢查目前安裝狀態，不做任何變更
# 模型另外下載：python3 -I setup/download_models.py --list  然後  python3 -I setup/download_models.py
#
# 這個腳本會：
#   1. 檢查機器（Apple Silicon、記憶體、硬碟空間）
#   2. 用 Homebrew 安裝 ffmpeg、espeak-ng、uv、git、whisper-cpp（耳朵：語音轉文字）、opencc（簡轉繁）（Homebrew 本身需要你先裝好，它要輸入密碼）
#   3. 讓 ~/ai-studio 指到這個資料夾（所有腳本預設都找 ~/ai-studio）
#   4. 安裝 ComfyUI v0.49.0（固定版本）＋官方 Registry 的 ComfyUI-GGUF 1.1.10
#   5. 建立音效環境 sfx-env（MOSS-SoundEffect）、英文配音環境 tts-env（Kokoro）、中文配音環境 tts-zh-env（Qwen3-TTS）、描述聲音配音環境 voxcpm-env（VoxCPM2）、
#      圖轉 3D 環境 3d-env（TripoSR），以及 earshot（秒出音效＋聆聽分析，指令裝到 ~/.local/bin/earshot）
#   6. 把工作流程放進 ComfyUI 側邊欄、建立輸出資料夾 ~/Desktop/AI素材
# 不需要 sudo。重複執行是安全的：已裝好的步驟會跳過。

set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${AI_OUTPUT:-$HOME/Desktop/AI素材}"
COMFY_TAG="v0.49.0"
GGUF_NODE_URL="https://cdn.comfy.org/city96/ComfyUI-GGUF/1.1.10/node.zip"
MOSS_COMMIT="934d6826b084c46a0d033402174d5f8ac4ed2519"
TRIPOSR_COMMIT="107cefdc244c39106fa830359024f6a2f1c78871"
EARSHOT_COMMIT="7a7f7c5c70d4a763a1eca4b3666af7c77e313f97"
CHECK=0; [[ "$1" == "--check" ]] && CHECK=1

say() { print -P "%F{cyan}==>%f $*"; }
warn() { print -P "%F{yellow}!!%f $*"; }
have() { command -v "$1" >/dev/null 2>&1; }

# ---------- 1. 機器檢查 ----------
say "檢查機器"
[[ "$(uname -s)" == "Darwin" && "$(uname -m)" == "arm64" ]] || { warn "需要 Apple Silicon（M 系列）Mac"; exit 1; }
MEM_GB=$(( $(sysctl -n hw.memsize) / 1073741824 ))
FREE_GB=$(df -g "$ROOT" | awk 'NR==2{print $4}')
echo "  晶片：$(sysctl -n machdep.cpu.brand_string)　記憶體：${MEM_GB}GB　可用硬碟：${FREE_GB}GB"
(( MEM_GB >= 16 )) || warn "記憶體少於 16GB：影片與音效可能跑不動"
(( FREE_GB >= 65 )) || warn "可用硬碟少於 65GB：模型約 55GB，另需暫存空間"

if (( CHECK )); then
  for t in brew ffmpeg espeak-ng uv git whisper-cli opencc; do have $t && echo "  ✓ $t" || echo "  ✗ $t"; done
  [[ -L "$HOME/ai-studio" || -d "$HOME/ai-studio" ]] && echo "  ✓ ~/ai-studio → $(cd ~/ai-studio && pwd -P)" || echo "  ✗ ~/ai-studio"
  for p in comfyui/.venv/bin/python comfyui/custom_nodes/ComfyUI-GGUF/nodes.py sfx-env/bin/python vendor/moss-tts/moss_soundeffect_v2 tts-env/bin/python tts-zh-env/bin/python voxcpm-env/bin/python 3d-env/bin/python vendor/TripoSR/tsr; do
    [[ -e "${AI_STUDIO:-$ROOT}/$p" ]] && echo "  ✓ $p" || echo "  ✗ $p"; done
  have earshot && echo "  ✓ earshot（$(earshot --version 2>/dev/null)）" || echo "  ✗ earshot"
  python3 -I "$ROOT/setup/download_models.py" --verify --no-hash || true
  exit 0
fi

# ---------- 2. 系統工具 ----------
say "系統工具（Homebrew）"
if ! have brew; then
  warn "找不到 Homebrew。請先到 https://brew.sh 依官方指示安裝（需要輸入你的 Mac 密碼），裝好後再執行本腳本。"
  exit 1
fi
for pkg in ffmpeg espeak-ng uv git whisper-cpp opencc; do
  brew list --versions $pkg >/dev/null 2>&1 || brew install $pkg
done

# ---------- 3. ~/ai-studio ----------
if [[ "$ROOT" != "$HOME/ai-studio" ]]; then
  if [[ ! -e "$HOME/ai-studio" ]]; then
    ln -s "$ROOT" "$HOME/ai-studio"; say "建立捷徑 ~/ai-studio → $ROOT"
  elif [[ "$(cd ~/ai-studio && pwd -P)" != "$(cd "$ROOT" && pwd -P)" ]]; then
    warn "~/ai-studio 已經存在且指向別處。請設定環境變數 AI_STUDIO=$ROOT 再使用腳本。"
  fi
fi
mkdir -p "$OUT"/{images,videos,music,sfx} "$ROOT/logs"

# ---------- 4. ComfyUI ----------
say "ComfyUI $COMFY_TAG"
cd "$ROOT"
if [[ ! -d comfyui/.git ]]; then
  git clone --depth 1 --branch "$COMFY_TAG" https://github.com/Comfy-Org/ComfyUI.git comfyui
fi
if [[ ! -x comfyui/.venv/bin/python ]]; then
  uv venv --python 3.13 comfyui/.venv
fi
export VIRTUAL_ENV="$ROOT/comfyui/.venv"
# ComfyUI 官方 Mac 說明用 PyTorch nightly；nightly 會下架，這裡先裝穩定版，失敗再改 nightly
if ! comfyui/.venv/bin/python -c "import torch" 2>/dev/null; then
  uv pip install torch torchvision torchaudio || \
  uv pip install --pre torch torchvision torchaudio --index-url https://download.pytorch.org/whl/nightly/cpu
fi
uv pip install -r comfyui/requirements.txt
uv pip install "gguf>=0.13.0" sentencepiece protobuf av
comfyui/.venv/bin/python -c "import torch; assert torch.backends.mps.is_available(), 'MPS 不可用'; print('  PyTorch', torch.__version__, 'MPS OK')"

say "ComfyUI-GGUF 1.1.10（官方 Registry）"
if [[ ! -f comfyui/custom_nodes/ComfyUI-GGUF/nodes.py ]]; then
  tmp=$(mktemp -d)
  curl -L --fail -s -o "$tmp/node.zip" "$GGUF_NODE_URL"
  mkdir -p comfyui/custom_nodes/ComfyUI-GGUF
  unzip -q "$tmp/node.zip" -d comfyui/custom_nodes/ComfyUI-GGUF
  rm -rf "$tmp"
fi

say "ComfyUI 工作流程放到側邊欄"
mkdir -p comfyui/user/default/workflows
cp -n workflows/*.json comfyui/user/default/workflows/ 2>/dev/null || true
unset VIRTUAL_ENV

# ---------- 5a. 音效環境 ----------
say "音效環境 sfx-env（MOSS-SoundEffect v2.0 程式碼 commit ${MOSS_COMMIT:0:7}）"
if [[ ! -d vendor/moss-tts/moss_soundeffect_v2 ]]; then
  mkdir -p vendor
  git clone --filter=blob:limit=2m https://github.com/OpenMOSS/MOSS-TTS.git vendor/moss-tts
  git -C vendor/moss-tts checkout -q "$MOSS_COMMIT"
fi
[[ -x sfx-env/bin/python ]] || uv venv --python 3.12 sfx-env
VIRTUAL_ENV="$ROOT/sfx-env" uv pip install -r setup/requirements-sfx.lock.txt

# ---------- 5b. 英文配音環境 ----------
say "英文配音環境 tts-env（Kokoro-82M）"
[[ -x tts-env/bin/python ]] || uv venv --python 3.12 tts-env
VIRTUAL_ENV="$ROOT/tts-env" uv pip install -r setup/requirements-tts.lock.txt

# ---------- 5c. 圖轉 3D 環境 ----------
say "圖轉 3D 環境 3d-env（TripoSR 程式碼 commit ${TRIPOSR_COMMIT:0:7}）"
if [[ ! -d vendor/TripoSR/tsr ]]; then
  mkdir -p vendor
  git clone -q https://github.com/VAST-AI-Research/TripoSR.git vendor/TripoSR
  git -C vendor/TripoSR checkout -q "$TRIPOSR_COMMIT"
fi
[[ -x 3d-env/bin/python ]] || uv venv --python 3.12 3d-env
VIRTUAL_ENV="$ROOT/3d-env" uv pip install -r setup/requirements-3d.lock.txt
"$ROOT/3d-env/bin/python" -c "import torchmcubes" 2>/dev/null || \
  VIRTUAL_ENV="$ROOT/3d-env" uv pip install --no-build-isolation "git+https://github.com/tatsy/torchmcubes.git"

# ---------- 5d. 中文配音環境 ----------
say "中文配音環境 tts-zh-env（Qwen3-TTS，qwen-tts 0.1.1）"
[[ -x tts-zh-env/bin/python ]] || uv venv --python 3.12 tts-zh-env
VIRTUAL_ENV="$ROOT/tts-zh-env" uv pip install -r setup/requirements-tts-zh.lock.txt

# ---------- 5d-2. 描述聲音的配音環境 ----------
say "配音環境 voxcpm-env（VoxCPM2，mlx-audio 0.6.13）"
[[ -x voxcpm-env/bin/python ]] || uv venv --python 3.12 voxcpm-env
VIRTUAL_ENV="$ROOT/voxcpm-env" uv pip install -r setup/requirements-voxcpm.lock.txt

# ---------- 5e. earshot（音效＋聆聽） ----------
say "earshot（MIT，commit ${EARSHOT_COMMIT:0:7}）"
if have earshot; then
  echo "  已安裝：$(command -v earshot)"
else
  [[ -x earshot-env/bin/python ]] || uv venv --python 3.12 earshot-env
  VIRTUAL_ENV="$ROOT/earshot-env" uv pip install "earshot[listen,mcp] @ git+https://github.com/Leonxlnx/earshot@${EARSHOT_COMMIT}"
  mkdir -p "$HOME/.local/bin"
  ln -sf "$ROOT/earshot-env/bin/earshot" "$HOME/.local/bin/earshot"
  echo "  指令：~/.local/bin/earshot（若 earshot 找不到，把 ~/.local/bin 加進 PATH）"
fi

chmod +x scripts/*.sh

# ---------- 6. 控制台 App ----------
say "AI 工作室控制台 App（雙擊開啟，不用 Claude 也能操作全部功能）"
zsh setup/make-console-app.sh || echo "  （App 沒建成也沒關係：zsh scripts/studio-console.sh 一樣能開）"

say "軟體安裝完成。下一步下載模型："
echo "  python3 -I setup/download_models.py --list     # 先看清單與大小（約 55GB，含聆聽模型）"
echo "  python3 -I setup/download_models.py            # 下載全部；或加 --only image image-control music video video-control sfx voice voice-zh voice-vox ears listen 3d"
echo "然後雙擊 ~/ai-studio/「AI 工作室.app」開啟控制台（會自動啟動 ComfyUI）；使用說明見 docs/CONSOLE.md"
