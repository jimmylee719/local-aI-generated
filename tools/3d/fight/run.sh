#!/bin/zsh
# 動漫打鬥鏡頭一鍵出片。
#   run.sh preview 輸出.png          9 格預覽＋特寫檢查（先看這個再出片）
#   run.sh full 輸出.mp4 [fps 60] [寬 1920] [高 1080]
# 其他參數（例如 --foe 角色.glb）用環境變數 ARGS 帶入。會自動排隊，全機一次只跑一個 Blender。
set -e
H=${0:A:h}; B=$H/../blender; PY=~/ai-studio/comfyui/.venv/bin/python
MODE=$1; OUT=${2:?用法：run.sh preview 輸出.png ｜ run.sh full 輸出.mp4}
W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
shot() { "$B" -b --factory-startup -noaudio -P "$H/punch_shot.py" -- "$@" ${=ARGS} 2>&1 | { grep -E --line-buffered 'CHECK|Error|找不到|排隊|line ' || true; } }
if [[ $MODE == preview ]]; then
  shot $W/a --only 0.1,0.72,1.0,1.133,1.2,1.4,1.8,2.4,3.1 --w 960 --h 540 --samples 12
  shot $W/b --only 0.95,1.2,1.7 --w 960 --h 540 --samples 12 --cam close
  for k in a b; do ffmpeg -v error -y -pattern_type glob -i "$W/$k/f*.png" -vf "scale=640:-1,tile=3x3:padding=4" -frames:v 1 $W/$k.png; done
  ffmpeg -v error -y -i $W/a.png -i $W/b.png -filter_complex vstack -frames:v 1 "$OUT"
else
  shot $W/a --fps ${3:-60} --w ${4:-1920} --h ${5:-1080} --samples 24
  "$PY" -I "$H/impact_post.py" $W/a "$OUT"
fi
ls -l "$OUT"
