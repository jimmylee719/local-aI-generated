#!/bin/zsh
# 「這片湖全是程式碼」：56 秒直式 1080p，從純色塊一層一層加到成品（Blender Cycles，全程式建模）。會自動排隊，全機一次只跑一個大程式。
#   run.sh still 1040 6          看幾格（影格 0–1678，可用逗號；層 0–6），約 5 秒一格，看 out/s
#   run.sh still 11150 6         單看加碼鏡頭：10000＋鏡頭(1–3)×1000＋場景秒數×30
#   run.sh audio                 旁白、配樂、音效（約 15 分鐘），並照旁白長度重排時間表 sched.json、重對字幕 caps.json
#   run.sh film 輸出.mp4         整支約 1.7 小時（MacBook Pro 約 4.5 小時）；先跑 audio；中斷後重跑會接著做，已算好的格子不重算
# 改題材：film.py（樹的位置、鏡頭、空拍機路線）、lake.py（材質、天空、霧）、vox.json（旁白）、caps.json（字幕分段，文字要和旁白一致）。
set -e
H=${0:A:h}; cd $H; S=~/ai-studio; B=$S/tools/3d/blender; CP=$S/comfyui/.venv/bin/python; [[ -x $CP ]] || CP=$S/sfx-env/bin/python        # 沒有 ComfyUI 的 Mac（MacBook Pro）用 sfx-env，一樣有 numpy、PIL
BP=$(ls -d /Applications/Blender.app/Contents/Resources/*/python/bin/python3.* | grep -E 'python3\.[0-9]+$' | head -1); export OPENBLAS_NUM_THREADS=1
blend() { $B -b -P lake.py -- "$@" 2>&1 | grep -E "^格 [0-9]+ L|建好|rror|排隊" || true; }
post() { for i in 0 1 2 3; do $BP post.py $1 $2 $i 4 & done; wait; }
case $1 in
  still) blend f=$2 L=${3:-6} w=${4:-540} spp=28 dir=out/s force=1 fogn=3; $BP post.py out/s out/s; echo "看 $H/out/s" ;;
  audio) mkdir -p snd
      $S/voxcpm-env/bin/python -I $S/scripts/gen-voice-vox.py vox.json
      if [[ ! -d $S/comfyui ]]; then python3 -I ~/.claude/skills/home-studio-remote/scripts/mac_music.py music.json; $CP sfx_local.py      # 沒有 ComfyUI、MOSS：配樂用 mac_music，空拍機和湖面聲用程式合成
      else python3 -I $S/scripts/gen-music.py music.json
      curl -s -X POST http://127.0.0.1:8188/free -H 'Content-Type: application/json' -d '{"unload_models":true,"free_memory":true}' || true
      $S/sfx-env/bin/python -I $S/scripts/gen-sfx.py sfx.json; fi
      earshot make "soft airy whoosh transition" -o snd/whoosh.wav --n 3; earshot make "deep soft cinematic boom impact" -o snd/boom.wav; earshot make "riser 2.5 seconds cinematic" -o snd/riser.wav
      python3 sched.py; python3 caps_fit.py ;;
  film) [[ -n $2 ]] || { echo "要給輸出檔名"; exit 1; }
      for L in 6 5 3 4 2 1 0; do blend f=$(python3 jobs.py $L | cut -d' ' -f2) L=$L w=1080 spp=28 dir=out/final fogn=3; done
      python3 - <<'P'
import subprocess, os, sys
m = []
for l in subprocess.check_output([sys.executable, "jobs.py"], text=True).splitlines():
    L, r = l.split(" ", 1)
    for x in r.split(","): a, b = map(int, x.split("-")); m += ["%d(L%s)" % (f, L) for f in range(a, b + 1) if not os.path.exists("out/final/f%04d_L%s.exr" % (f, L))]
if m: sys.exit("還缺 %d 格，重跑同一個指令會補上：%s" % (len(m), " ".join(m[:8])))
P
      mkdir -p out/png; post out/final out/png; $CP compose.py out/film.mp4
      if [[ -f snd/boom.wav ]]; then O=${AI_OUTPUT:-$HOME/Desktop/AI素材}; python3 -c 'import numpy' 2>/dev/null && PY=python3 || PY=$CP
        $PY mix.py "$(ls $O/music/dawn-lake/lake_a_*.(mp3|wav)(N) | head -1)"; ffmpeg -v error -n -i out/film.mp4 -i out/mix.wav -c:v copy -c:a aac -b:a 256k -movflags +faststart $2
      else cp -n out/film.mp4 $2; echo "沒有音軌（先跑 run.sh audio）"; fi; echo "完成：$2" ;;
  *) sed -n 2,7p $0 ;;
esac
