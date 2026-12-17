#!/usr/bin/env python3
"""動漫打鬥特效（2026-12-17 為「張力」鏡頭寫）：FastWan 做不出來、要靠程式做的部分。

用法：python -I anime_fx.py 輸入(.mp4 或 .png) 輸出.mp4 fx.json
輸入是圖片時用 fx.json 的 "duration"（秒）變成影片。輸出 24fps、H.264。

fx.json（時間單位秒；座標是畫面比例 0–1；每一項都可省略）：
{
  "duration": 1.5,            # 輸入是圖片時的長度
  "trim": [0.3, 1.5],         # 只取輸入影片的這一段（切掉開頭暖機幀）
  "step": 2,                  # 動漫「一拍二」：每 2 格才換一張畫（1＝每格都動）
  "zoom":  [{"t": 0, "dur": 0.4, "from": 1.0, "to": 1.25, "cx": 0.3, "cy": 0.5, "ease": "out"}],
  "shake": [{"t": 0.4, "dur": 0.5, "amp": 0.03, "decay": true, "seed": 1}],
  "whip":  [{"t": 0, "dur": 0.15, "dir": -1, "dist": 0.6}],      # 甩鏡：橫向位移＋動態模糊
  "speed_lines": [{"t": 0, "dur": 1.5, "cx": 0.2, "cy": 0.5, "count": 70, "alpha": 0.8,
                   "inner": 0.35, "color": [255,255,255], "mode": "radial"}],  # mode: radial 集中線 / horizontal 橫向流線
  "shockwave":   [{"t": 0.2, "dur": 0.9, "cx": 0.5, "cy": 0.55, "r0": 0.0, "r1": 0.9, "squash": 0.45,
                   "width": 0.025, "color": [255,255,255]}],
  "impact": [{"t": 0.0, "frames": 3, "cx": 0.6, "cy": 0.45, "rays": 28}],   # 黑白墨線衝擊幀，逐格黑白反轉
  "flash":  [{"t": 0.0, "frames": 1, "color": [255,255,255]}],
  "grade":  {"sat": 1.1, "contrast": 1.05, "grain": 0.03}               # 統一調色＋細顆粒（去塑膠感）
}
只用 numpy、PIL、ffmpeg。
"""
import json, math, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageEnhance

if len(sys.argv) < 4:
    sys.exit(__doc__)
src, dst, cfg = sys.argv[1], sys.argv[2], json.load(open(sys.argv[3]))
FPS = 24


def read_frames(path):
    if path.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
        im = Image.open(path).convert("RGB")
        n = max(1, round(cfg.get("duration", 1.5) * FPS))
        a = np.asarray(im)
        return [a] * n
    W, H = map(int, subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                     "stream=width,height", "-of", "csv=p=0", path],
                                    capture_output=True, text=True).stdout.strip().split(","))
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", f"fps={FPS}", "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    fr = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)
    return list(fr)


frames = read_frames(src)
if "trim" in cfg:
    a, b = cfg["trim"]
    frames = frames[int(a * FPS):int(b * FPS)]
H, W = frames[0].shape[:2]
N = len(frames)
step = max(1, int(cfg.get("step", 1)))
frames = [frames[(i // step) * step] for i in range(N)]


def active(e, i):
    t = i / FPS
    return e["t"] <= t < e["t"] + e.get("dur", 1e9)


def prog(e, i):
    p = (i / FPS - e["t"]) / max(1e-6, e.get("dur", 1))
    p = min(1.0, max(0.0, p))
    ease = e.get("ease", "out")
    if ease == "out":
        return 1 - (1 - p) ** 3
    if ease == "in":
        return p ** 3
    return p


def zoom_img(im, s, cx, cy):
    if abs(s - 1) < 1e-4:
        return im
    w, h = im.size
    nw, nh = w / s, h / s
    x0 = min(max(cx * w - nw / 2, 0), w - nw)
    y0 = min(max(cy * h - nh / 2, 0), h - nh)
    return im.resize((w, h), Image.BICUBIC, box=(x0, y0, x0 + nw, y0 + nh))


def shift_img(im, dx, dy):
    # 位移後邊緣用放大填滿：先放大 1+2*|位移| 再裁切
    w, h = im.size
    m = 1 + 2 * max(abs(dx) / w, abs(dy) / h) + 0.002
    big = im.resize((int(w * m), int(h * m)), Image.BICUBIC)
    ox = (big.width - w) / 2 - dx
    oy = (big.height - h) / 2 - dy
    return big.crop((int(ox), int(oy), int(ox) + w, int(oy) + h))


def speed_lines(i, e, rng_seed):
    rng = np.random.default_rng(rng_seed * 1000 + (i // 2))   # 每 2 格換一次線（動漫感）
    layer = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(layer)
    cx, cy = e.get("cx", 0.5) * W, e.get("cy", 0.5) * H
    R = math.hypot(W, H)
    if e.get("mode", "radial") == "radial":
        for _ in range(e.get("count", 70)):
            ang = rng.uniform(0, 2 * math.pi)
            r0 = R * rng.uniform(e.get("inner", 0.35), e.get("inner", 0.35) + 0.25)
            wdt = rng.uniform(0.003, 0.012) * R
            a1, a2 = ang - wdt / R, ang + wdt / R
            pts = [(cx + r0 * math.cos(ang), cy + r0 * math.sin(ang)),
                   (cx + R * math.cos(a1), cy + R * math.sin(a1)),
                   (cx + R * math.cos(a2), cy + R * math.sin(a2))]
            d.polygon(pts, fill=int(255 * rng.uniform(0.6, 1)))
    else:
        for _ in range(e.get("count", 40)):
            y = rng.uniform(0, H)
            x0 = rng.uniform(-0.3, 1) * W
            ln = rng.uniform(0.2, 0.6) * W
            d.line([(x0, y), (x0 + ln, y)], fill=int(255 * rng.uniform(0.5, 1)), width=int(rng.uniform(1, 4)))
    return layer, e.get("color", [255, 255, 255]), e.get("alpha", 0.8)


def shockwave(i, e):
    """沙塵爆風圈：粗、邊緣不規則、內側有一層漸淡的塵霧（細圓線看起來像水波，不像衝擊波）。"""
    p = prog(dict(e, ease="out"), i)
    cx, cy = e.get("cx", 0.5) * W, e.get("cy", 0.5) * H
    r = max(2.0, (e.get("r0", 0) + (e.get("r1", 0.9) - e.get("r0", 0)) * p) * W)
    sq = e.get("squash", 0.45)
    wdt = max(3.0, e.get("width", 0.04) * W * (1 - 0.5 * p))
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    dx, dy = (xx - cx) / r, (yy - cy) / (r * sq)
    d = np.sqrt(dx * dx + dy * dy)
    ang = np.arctan2(dy, dx)
    rng = np.random.default_rng(e.get("seed", 3))
    wob = sum(rng.uniform(0.01, 0.035) * np.sin(k * ang + rng.uniform(0, 6.28) + p * k) for k in (3, 5, 9, 17))
    dd = (d - 1 - wob) * r / wdt
    band = np.exp(-np.where(dd > 0, dd * 1.6, dd * 0.6) ** 2)          # 外緣銳利、內緣拖長
    dome = np.clip(1 - d, 0, 1) ** 0.6 * e.get("dome", 0.35) * (1 - p)
    a = np.clip(band + dome, 0, 1) * (1 - p) ** 0.6
    layer = Image.fromarray((a * 255).astype(np.uint8))
    return layer, e.get("color", [250, 240, 220]), 1.0


def impact(arr, i, e, k):
    g = np.asarray(Image.fromarray(arr).convert("L"), np.float32)
    edges = np.asarray(Image.fromarray(g.astype(np.uint8)).filter(ImageFilter.FIND_EDGES), np.float32)
    ink = (g < np.percentile(g, 45)) | (edges > 60)
    out = np.where(ink, 0, 255).astype(np.uint8)
    im = Image.fromarray(out)
    d = ImageDraw.Draw(im)
    rng = np.random.default_rng(100 + k)
    cx, cy = e.get("cx", 0.5) * W, e.get("cy", 0.5) * H
    R = math.hypot(W, H)
    for _ in range(e.get("rays", 28)):          # 從衝擊點放射出去的黑色尖楔
        ang = rng.uniform(0, 2 * math.pi)
        r0 = R * rng.uniform(0.08, 0.3)
        sp = rng.uniform(0.01, 0.04)
        d.polygon([(cx + r0 * math.cos(ang), cy + r0 * math.sin(ang)),
                   (cx + R * math.cos(ang - sp), cy + R * math.sin(ang - sp)),
                   (cx + R * math.cos(ang + sp), cy + R * math.sin(ang + sp))], fill=0)
    a = np.asarray(im)
    if k % 2 == 1:                              # 逐格黑白反轉
        a = 255 - a
    return np.stack([a] * 3, -1)


out = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                        "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16", dst],
                       stdin=subprocess.PIPE)
grade = cfg.get("grade")
for i in range(N):
    im = Image.fromarray(frames[i])
    for e in cfg.get("zoom", []):
        if i / FPS >= e["t"]:
            p = prog(e, i)
            im = zoom_img(im, e["from"] + (e["to"] - e["from"]) * p, e.get("cx", 0.5), e.get("cy", 0.5))
    for e in cfg.get("whip", []):
        if active(e, i):
            p = prog(dict(e, ease="in"), i)
            dx = e.get("dir", 1) * e.get("dist", 0.6) * W * p
            im = shift_img(im, dx, 0)
            blur = int(10 + 60 * p)
            arr = np.asarray(im, np.float32)
            k = np.ones(blur) / blur
            arr = np.apply_along_axis(lambda r: np.convolve(r, k, mode="same"), 1, arr)
            im = Image.fromarray(arr.clip(0, 255).astype(np.uint8))
    for j, e in enumerate(cfg.get("shake", [])):
        if active(e, i):
            rng = np.random.default_rng(e.get("seed", 1) * 997 + i)
            p = prog(dict(e, ease="lin"), i)
            amp = e.get("amp", 0.03) * (1 - p if e.get("decay", True) else 1)
            im = shift_img(im, rng.uniform(-1, 1) * amp * W, rng.uniform(-1, 1) * amp * H)
    arr = np.asarray(im).astype(np.float32)
    layers = []
    for j, e in enumerate(cfg.get("speed_lines", [])):
        if active(e, i):
            layers.append(speed_lines(i, e, j + 1))
    for e in cfg.get("shockwave", []):
        if active(e, i):
            layers.append(shockwave(i, e))
    for lay, col, al in layers:
        m = np.asarray(lay, np.float32)[..., None] / 255 * al
        arr = arr * (1 - m) + np.array(col, np.float32) * m
    frame = arr.clip(0, 255).astype(np.uint8)
    if grade:
        g = Image.fromarray(frame)
        g = ImageEnhance.Color(g).enhance(grade.get("sat", 1))
        g = ImageEnhance.Contrast(g).enhance(grade.get("contrast", 1))
        frame = np.asarray(g).astype(np.float32)
        frame = frame.clip(0, 255).astype(np.uint8)
    hit = False
    for e in cfg.get("impact", []):
        k = i - round(e["t"] * FPS)
        if 0 <= k < e.get("frames", 3):
            frame = impact(frame, i, e, k)
            hit = True
    if grade and grade.get("grain") and not hit:   # 衝擊幀不加顆粒（會變雜點）
        f = frame.astype(np.float32) + np.random.default_rng(i).normal(0, 255 * grade["grain"], frame.shape[:2])[..., None]
        frame = f.clip(0, 255).astype(np.uint8)
    for e in cfg.get("flash", []):
        k = i - round(e["t"] * FPS)
        if 0 <= k < e.get("frames", 1):
            frame = np.full_like(frame, e.get("color", [255, 255, 255]))
    out.stdin.write(frame.tobytes())
out.stdin.close()
out.wait()
print(f"{dst}  {N} 格 {N / FPS:.2f} 秒 {W}x{H}")
