#!/usr/bin/env python3
"""用 FastWan 串接多段，做出比 3.4 秒更長的圖生影片。
每一段用上一段「校色後的最後一格」當起始圖；每一格都把顏色拉回原始起始圖（避免越接越暗、越偏色）；
接起來後去掉重複的接縫格，裁成指定秒數。

用法：
  ~/ai-studio/comfyui/.venv/bin/python -I chain_i2v.py chain.json
chain.json：
  {"name": "cat_forest", "folder": "cat-grooming", "image": "~/Desktop/AI素材/images/x/start.png",
   "w": 1280, "h": 704, "frames": 81, "seed": 100, "seconds": 15, "color_match": 0.75,
   "style": "（選填）每段共用的描述，接在前面",
   "segments": ["第 1 段動作", "第 2 段動作", ...]}
- 每段 81 格＝3.4 秒（24fps）；15 秒需要 5 段（第 2 段起每段多 80 格）。
- color_match：0＝不校色，1＝完全拉回起始圖的平均色與對比。0.75 實測自然。
輸出：AI_OUTPUT/videos/<folder>/<name>.mp4（以及每段原始檔 <name>_segN_00001_.mp4）
"""
import json, os, subprocess, sys, tempfile
import numpy as np
from PIL import Image

STUDIO = os.environ.get("AI_STUDIO", os.path.expanduser("~/ai-studio"))
OUTPUT = os.environ.get("AI_OUTPUT", os.path.expanduser("~/Desktop/AI素材"))
cfg = json.load(open(sys.argv[1]))
W, H, F = cfg.get("w", 1280), cfg.get("h", 704), cfg.get("frames", 81)
FPS = 24
K = cfg.get("color_match", 0.75)
name, folder = cfg["name"], cfg["folder"]
outdir = os.path.join(OUTPUT, "videos", folder)
tmp = tempfile.mkdtemp()

ref = np.asarray(Image.open(os.path.expanduser(cfg["image"])).convert("RGB").resize((W, H), Image.LANCZOS)).astype(np.float32)
rm, rs = ref.reshape(-1, 3).mean(0), ref.reshape(-1, 3).std(0)


def match(f):
    if K <= 0:
        return f
    m, s = f.reshape(-1, 3).mean(0), f.reshape(-1, 3).std(0) + 1e-3
    g = (f - m) / s * rs + rm
    return np.clip(K * g + (1 - K) * f, 0, 255)


def frames_of(path):
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", path, "-vf", f"scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3).astype(np.float32)


start = os.path.expanduser(cfg["image"])
allf = []
for k, text in enumerate(cfg["segments"]):
    seg = f"{name}_seg{k + 1}"
    job = {"jobs": [{"image": start, "text": (cfg.get("style", "") + " " + text).strip(), "name": seg, "folder": folder,
                     "w": W, "h": H, "frames": F, "seed": cfg.get("seed", 1) + k}]}
    jp = os.path.join(tmp, f"{seg}.json"); json.dump(job, open(jp, "w"))
    subprocess.run([os.path.join(STUDIO, "comfyui", ".venv", "bin", "python"), "-I", os.path.join(STUDIO, "scripts", "gen-wan-i2v.py"), jp], check=True)
    fr = np.stack([match(f) for f in frames_of(os.path.join(outdir, f"{seg}_00001_.mp4"))])
    allf.append(fr if k == 0 else fr[1:])  # 第 2 段起去掉和上一段重複的第一格
    start = os.path.join(tmp, f"{seg}_last.png")
    Image.fromarray(fr[-1].astype(np.uint8)).save(start)
    print(f"[{k + 1}/{len(cfg['segments'])}] {seg} {len(fr)} frames", flush=True)

video = np.concatenate(allf)[: int(round(cfg.get("seconds", 15) * FPS))].astype(np.uint8)
out = os.path.join(outdir, f"{name}.mp4")
p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                      "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out], stdin=subprocess.PIPE)
p.stdin.write(video.tobytes()); p.stdin.close(); p.wait()
print("ok", out, f"{len(video) / FPS:.2f}s", flush=True)
