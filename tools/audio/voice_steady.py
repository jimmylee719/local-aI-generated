#!/usr/bin/env python3
"""旁白音高檢查：一段旁白分成很多句錄，有沒有哪幾句突然變高或變低、變成氣音。
用法：~/ai-studio/sfx-env/bin/python -I tools/audio/voice_steady.py 資料夾或多個 .wav [--max 2] [--fix 輸出資料夾]
  印出中位數、每句差幾個半音；超過 --max 的列出來（換種子重錄，挑最接近的）。
  --fix：把偏掉的句子音高拉回中位數（最多 3 個半音），存到新資料夾，原檔不動。只當最後手段，先重錄。
結束代碼：0 都穩、2 有句子要重錄。只有幾個字的短句量不到音高時會標「量不到」，要自己聽。
"""
import argparse
import glob
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

os.environ.setdefault("OMP_NUM_THREADS", "1")    # 已經分 4 個行程，不要每個再搶滿 CPU
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("VECLIB_MAXIMUM_THREADS", "1")
import librosa
import numpy as np
import soundfile as sf


def pitch(path):
    """這一句每一小段的音高（Hz），只留有唸出聲的。"""
    y, sr = librosa.load(path, sr=16000)
    p = librosa.pyin(y, fmin=55, fmax=400, sr=sr, frame_length=1024)[0]
    return p[~np.isnan(p)]


def shift(job):
    src, dst, steps = job
    y, sr = librosa.load(src, sr=None)
    if steps:
        loud = np.sqrt(np.mean(y ** 2))
        y = librosa.effects.pitch_shift(y, sr=sr, n_steps=steps)
        y *= loud / max(1e-6, np.sqrt(np.mean(y ** 2)))
        y *= min(1, .89 / max(1e-6, np.abs(y).max()))
    sf.write(dst, y, sr, subtype="PCM_16")


def measure(files, ref=None):
    with ProcessPoolExecutor(4) as ex:
        raw = list(ex.map(pitch, files))
    every = np.concatenate(raw)
    if not len(every):
        return None, []
    mid = ref or float(np.median(every))
    # 離整體 10 個半音以上的是抓錯（氣音常被當成很高的音），先丟掉再取每句的中位數
    raw = [p[abs(12 * np.log2(p / mid)) < 10] for p in raw]
    hz = [float(np.median(p)) if len(p) >= 5 else None for p in raw]
    if not ref and any(hz):
        mid = float(np.median([h for h in hz if h]))
    return mid, [12 * np.log2(h / mid) if h else None for h in hz]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--max", type=float, default=2.0, help="差超過幾個半音算偏掉")
    ap.add_argument("--ref", type=float, help="改跟這個音高（Hz）比，不用這批的中位數")
    ap.add_argument("--fix", metavar="資料夾")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    files = [f for p in a.paths for f in (sorted(glob.glob(os.path.join(p, "*.wav"))) if os.path.isdir(p) else [p])]
    if not files:
        sys.exit("沒有找到 .wav")
    mid, off = measure(files, a.ref)
    if mid is None:
        sys.exit("整批都量不到音高")
    bad = [i for i, d in enumerate(off) if d is None or abs(d) > a.max]
    if a.json:
        print(json.dumps({"hz": round(mid, 1), "off": {os.path.basename(f): None if d is None else round(d, 2) for f, d in zip(files, off)},
                          "bad": [os.path.basename(files[i]) for i in bad]}, ensure_ascii=False))
    else:
        good = [abs(d) for d in off if d is not None]
        print(f"{len(files)} 句，中位數 {mid:.0f} Hz，平均差 {np.mean(good):.1f} 個半音、最大 {max(good):.1f}；要重錄 {len(bad)} 句")
        for i in bad:
            print(f"  {os.path.basename(files[i])}：" + ("量不到音高（太短或氣音），請用耳朵聽" if off[i] is None else f"{off[i]:+.1f} 個半音"))
    if a.fix:
        os.makedirs(a.fix, exist_ok=True)
        with ProcessPoolExecutor(4) as ex:
            list(ex.map(shift, [(f, os.path.join(a.fix, os.path.basename(f)),
                                 0 if d is None or abs(d) < .5 else -max(-3, min(3, d))) for f, d in zip(files, off)]))
        print("拉平後存到", a.fix)
    sys.exit(2 if bad else 0)
