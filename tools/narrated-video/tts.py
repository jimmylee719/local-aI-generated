#!/usr/bin/env python3
"""英文旁白：依 project.json 為每段生成 Kokoro 語音（本機、Apache-2.0），一句一檔再串起來，
並記錄每句的起訖時間，給 render.py 做字幕與畫面同步。

用法：
  PHONEMIZER_ESPEAK_LIBRARY=/opt/homebrew/lib/libespeak-ng.dylib \
  ~/ai-studio/tts-env/bin/python -I tts.py project.json [段落id ...]

project.json 重點欄位（完整範例見 examples/narrated-video/project.json）：
  "voice": "am_michael"   男聲；女聲可用 af_heart、af_bella 等（Kokoro 官方清單）
  "speed": 1.0            語速
  "gap": 0.25             句與句之間的停頓（秒）
  "build_dir": "build"    暫存旁白與時間軸（相對於 project.json）
  "segments": [{"id": "seg1", "tail": 1.5, "cues": [{"en": "字幕英文", "zh": "字幕中文", "tts": "（選填）實際念的文字"}]}]
  "tts" 用來修正發音：縮寫拆開念（"R Q one"）、或用 Kokoro 的音標語法 [Xience](/zˈIəns/)。
輸出：<build_dir>/<段落id>/narration.wav（48kHz，已做響度標準化 -16 LUFS）與 timing.json
"""
import json, os, subprocess, sys
import numpy as np, soundfile as sf
from kokoro import KPipeline

proj_path = os.path.abspath(sys.argv[1])
base = os.path.dirname(proj_path)
cfg = json.load(open(proj_path))
only = sys.argv[2:]
build = os.path.join(base, os.path.expanduser(cfg.get("build_dir", "build")))
p = KPipeline(lang_code=cfg.get("lang_code", "a"), repo_id="hexgrad/Kokoro-82M")
SR = 24000
LEAD = cfg.get("lead", 0.6)  # 每段開頭先留一點空白
voice, speed, gap = cfg.get("voice", "am_michael"), cfg.get("speed", 1.0), cfg.get("gap", 0.25)
total = 0.0
for seg in cfg["segments"]:
    if only and seg["id"] not in only:
        continue
    out = os.path.join(build, seg["id"]); os.makedirs(out, exist_ok=True)
    pieces, timing, t = [np.zeros(int(LEAD * SR), np.float32)], [], LEAD
    for i, c in enumerate(seg["cues"]):
        a = np.concatenate([x.numpy() for _, _, x in p(c.get("tts", c["en"]), voice=voice, speed=speed)])
        nz = np.nonzero(np.abs(a) > 0.005)[0]  # 修掉頭尾靜音
        a = a[max(0, nz[0] - 240): nz[-1] + 1200] if len(nz) else a
        d = len(a) / SR
        timing.append({"i": i, "start": round(t, 3), "end": round(t + d, 3)})
        pieces += [a, np.zeros(int(gap * SR), np.float32)]
        t += d + gap
    pieces.append(np.zeros(int(seg.get("tail", 1.5) * SR), np.float32))
    audio = np.concatenate(pieces)
    sf.write(f"{out}/narration_24k.wav", audio, SR)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", f"{out}/narration_24k.wav", "-ar", "48000",
                    "-af", "highpass=f=70,loudnorm=I=-16:TP=-1.5", f"{out}/narration.wav"], check=True)
    dur = len(audio) / SR
    json.dump({"duration": round(dur, 3), "cues": timing}, open(f"{out}/timing.json", "w"), indent=1)
    total += dur
    print(seg["id"], f"{dur:.1f}s", flush=True)
print(f"total {total:.1f}s")
