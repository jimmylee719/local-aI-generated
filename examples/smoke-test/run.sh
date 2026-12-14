#!/bin/zsh
# 全流程煙霧測試：依序跑 生圖 → 生音樂 → 生音效 → 生影片 → 英文配音＋雙語字幕影片 → 任意影片燒字幕 → 中文配音 → earshot 音效與聆聽。
# 每一步記錄耗時，結果在 ~/Desktop/AI素材/*/toolkit-demo/。整套約 10 分鐘。
# 用法（在專案根目錄）：zsh examples/smoke-test/run.sh [--skip-sfx]
set -e
S="${AI_STUDIO:-$HOME/ai-studio}"
OUT="${AI_OUTPUT:-$HOME/Desktop/AI素材}"
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
PY="$S/comfyui/.venv/bin/python"
export PHONEMIZER_ESPEAK_LIBRARY=/opt/homebrew/lib/libespeak-ng.dylib
step() { print -P "\n%F{cyan}==> $1%f"; T0=$(date +%s); }
done_() { echo "    ✓ $(( $(date +%s) - T0 )) 秒"; }

# ComfyUI 沒開就在背景啟動
if [[ "$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8188/)" != 200 ]]; then
  step "啟動 ComfyUI"
  nohup "$ROOT/scripts/start-comfyui.sh" > "$S/logs/comfyui.log" 2>&1 &
  for i in {1..90}; do sleep 2; [[ "$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8188/)" == 200 ]] && break; done
  done_
fi

step "1. 生圖（Z-Image-Turbo，2 張 1920×1088）"
"$PY" -I "$ROOT/scripts/gen-batch.py" "$HERE/image_jobs.json"; done_

step "2. 生音樂（ACE-Step 1.5，30 秒 lo-fi）"
"$PY" -I "$ROOT/scripts/gen-music.py" "$HERE/music_jobs.json"; done_

if [[ "$1" != "--skip-sfx" ]]; then
  step "3. 生音效（MOSS-SoundEffect，5 秒雨聲；不經 ComfyUI，先釋放 ComfyUI 記憶體）"
  curl -s -X POST http://127.0.0.1:8188/free -H 'Content-Type: application/json' -d '{"unload_models":true,"free_memory":true}' >/dev/null || true
  "$S/sfx-env/bin/python" -I "$ROOT/scripts/gen-sfx.py" "$HERE/sfx_jobs.json"; done_
fi

step "4. 生影片（FastWan 3 步，960×544、81 格）"
"$PY" -I "$ROOT/scripts/gen-wan-i2v.py" "$HERE/video_jobs.json"; done_

step "5. 英文配音＋雙語字幕旁白影片（Kokoro → render → concat）"
curl -s -X POST http://127.0.0.1:8188/free -H 'Content-Type: application/json' -d '{"unload_models":true,"free_memory":true}' >/dev/null || true
P="$ROOT/examples/narrated-video/project.json"
"$S/tts-env/bin/python" -I "$ROOT/tools/narrated-video/tts.py" "$P"
"$PY" -I "$ROOT/tools/narrated-video/render.py" "$P"
"$PY" -I "$ROOT/tools/narrated-video/concat.py" "$P"; done_

step "6. 任意影片燒雙語字幕（把第 4 步的影片加上中英字幕）"
"$PY" -I "$ROOT/tools/subtitles/burn_subs.py" "$OUT/videos/toolkit-demo/demo_waves_00001_.mp4" "$OUT/videos/toolkit-demo/demo_waves_subtitled.mp4" \
  --en "$HERE/demo_en.srt" --zh "$HERE/demo_zh.srt"; done_

step "7. 音訊數據檢查"
"$S/sfx-env/bin/python" -I "$ROOT/tools/audio/audio_check.py" "$OUT"/music/toolkit-demo/*.mp3 $( [[ "$1" != "--skip-sfx" ]] && echo "$OUT/sfx/toolkit-demo/rain_on_window.wav" ) || true
step "8. 耳朵：分析測試音樂、把旁白轉回文字"
"$S/sfx-env/bin/python" -I "$ROOT/tools/ears/listen.py" analyze "$OUT"/music/toolkit-demo/*.mp3 || true
if [[ -f "$S/models-ears/ggml-large-v3-turbo-q8_0.bin" ]]; then
  "$S/sfx-env/bin/python" -I "$ROOT/tools/ears/listen.py" transcribe "$ROOT/examples/narrated-video/build/seg2_pipelines/narration.wav" --lang en --out "$OUT/videos/toolkit-demo/narration_heard" || true
fi
done_

if [[ -x "$S/tts-zh-env/bin/python" && -d "$S/models-tts-zh/Qwen3-TTS-12Hz-1.7B-CustomVoice" ]]; then
  step "9. 中文配音（Qwen3-TTS，一句話）＋聽打回來比對"
  "$S/tts-zh-env/bin/python" -I "$ROOT/scripts/gen-voice-zh.py" "$HERE/voice_zh_jobs.json" 2>&1 | grep -v -i sox || true
  if [[ -f "$S/models-ears/ggml-large-v3-turbo-q8_0.bin" ]]; then
    "$S/sfx-env/bin/python" -I "$ROOT/tools/ears/listen.py" transcribe "$OUT/voice/toolkit-demo/zh_hello.wav" --lang zh --out "$OUT/voice/toolkit-demo/zh_hello_heard" >/dev/null 2>&1 \
      && echo "  聽打結果：$(cat "$OUT/voice/toolkit-demo/zh_hello_heard.txt")"
  fi
  done_
fi

if command -v earshot >/dev/null 2>&1; then
  step "10. earshot：秒出音效（營火循環、一組 UI 音）＋聆聽檢查"
  mkdir -p "$OUT/sfx/toolkit-demo"
  earshot make "campfire crackling, 10 seconds" -o "$OUT/sfx/toolkit-demo/earshot_campfire.wav" | head -1
  earshot make --set ui --theme soft -o "$OUT/sfx/toolkit-demo/earshot_ui/" | head -1
  earshot describe "$OUT/sfx/toolkit-demo/earshot_campfire.wav" 2>/dev/null | head -1 || echo "  （聆聽模型未下載：python3 -I setup/download_models.py --only listen）"
  done_
fi
print -P "\n%F{green}全部完成%f。成品在 $OUT/{images,music,sfx,videos,voice}/toolkit-demo/"
