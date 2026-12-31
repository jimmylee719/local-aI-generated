#!/bin/zsh
# 影片口白 → 自動字幕：Whisper 聽打（切成字幕用短句、中文自動轉繁體）→ 燒進影片或做成可開關的字幕軌。
# 用法：
#   zsh auto_subs.sh 輸入.mp4 輸出.mp4 [zh|en|ja|auto] [--soft]
# 產物：輸出.mp4，以及同名的 _<語言>.srt（可以先改錯字，再用 burn_subs.py 重燒一次）。
# 要中英雙語：先跑這支得到 srt，請 Claude 把 srt 逐段翻譯成另一種語言（時間軸不動），再用
#   burn_subs.py 輸入.mp4 輸出_雙語.mp4 --en xx_en.srt --zh xx_zh.srt
set -e
[[ $# -lt 2 ]] && { sed -n 2,7p "$0"; exit 1; }
SRC=$1; DST=$2; LANG_=${3:-auto}; SOFT=$4
[[ "$LANG_" == --soft ]] && { LANG_=auto; SOFT=--soft; }
[[ "$(cd "$(dirname "$SRC")" && pwd)/$(basename "$SRC")" == "$(cd "$(dirname "$DST")" && pwd)/$(basename "$DST")" ]] && { echo "輸出不能跟輸入同一個檔案"; exit 1; }
STUDIO=${AI_STUDIO:-~/ai-studio}
HERE=${0:A:h}
BASE=${DST:r}_${LANG_}
$STUDIO/sfx-env/bin/python -I $HERE/../ears/listen.py transcribe "$SRC" --lang $LANG_ --subs --out "$BASE"
FLAG=--en; [[ $LANG_ == zh ]] && FLAG=--zh
if [[ $LANG_ == auto ]] && grep -q '[一-龥]' "$BASE.srt"; then FLAG=--zh; fi
PY=$STUDIO/comfyui/.venv/bin/python; [[ -x $PY ]] || PY=$STUDIO/sfx-env/bin/python   # MacBook Pro 沒有 ComfyUI
$PY -I $HERE/burn_subs.py "$SRC" "$DST" $FLAG "$BASE.srt" $SOFT
echo "字幕檔：$BASE.srt"
