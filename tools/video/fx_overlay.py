#!/usr/bin/env python3
"""在影片上疊程式特效：AI 影片模型做不出來的動作（2026-12-17 實測 FastWan 做不到）。
  fog     一層半透明的霧在指定的高度區間裡橫向飄（FastWan 寫 fog drifts 幾乎不動）
  meteor  流星在指定時間從 A 劃到 B，帶漸淡的尾巴（FastWan 會變成停在天上的粗彗星）
  petals  花瓣從上往下飄、左右搖（前景大顆模糊、後面小顆清楚）

用法：python -I fx_overlay.py 輸入.mp4 輸出.mp4 fx.json
fx.json（每一項都可省略；座標都用畫面比例 0–1；speed＝每秒移動畫面寬度的比例）：
{
  "fog":    [{"y0": 0.30, "y1": 0.65, "alpha": 0.35, "speed": 0.03, "scale": 0.20, "color": [225,228,235], "seed": 1}],
  "meteor": [{"t": 0.6, "dur": 0.7, "from": [0.08,0.10], "to": [0.42,0.32], "len": 0.14, "width": 3, "color": [255,250,235]}],
  "petals": {"count": 40, "color": [246,176,196], "size": 0.010, "speed": 0.07, "seed": 1}
}
原影片不動，只是疊上去，所以顏色、構圖和 AI 影片一樣；適合先 color_lock 再疊。只用 numpy、PIL、ffmpeg。
"""
import json, math, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

if len(sys.argv) < 4:
    sys.exit(__doc__)
src, dst, cfg = sys.argv[1], sys.argv[2], json.load(open(sys.argv[3]))

probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height,r_frame_rate", "-of", "csv=p=0", src],
                       capture_output=True, text=True).stdout.strip().split(",")
W, H = int(probe[0]), int(probe[1])
num, den = probe[2].split("/")
FPS = float(num) / float(den)
yy = np.arange(H, dtype=np.float32)[:, None] / H


def tile_noise(w, h, cells_x, cells_y, rng):
    """左右可以無縫接起來的柔和雜訊（0–1）。"""
    low = rng.random((cells_y, cells_x)).astype(np.float32)
    wide = np.concatenate([low, low, low], axis=1)
    im = Image.fromarray((wide * 255).astype(np.uint8)).resize((w * 3, h), Image.BICUBIC)
    a = np.asarray(im.filter(ImageFilter.GaussianBlur(h / cells_y / 2)), np.float32)[:, w:2 * w] / 255
    a = (a - a.min()) / max(1e-6, a.max() - a.min())
    return a


fogs = []
for f in cfg.get("fog", []):
    rng = np.random.default_rng(f.get("seed", 1))
    sc = f.get("scale", 0.2)
    n = 0.65 * tile_noise(W, H, max(3, int(1 / sc)), max(2, int(0.6 / sc)), rng) + \
        0.35 * tile_noise(W, H, max(6, int(2.5 / sc)), max(3, int(1.5 / sc)), rng)
    n = np.clip((n - 0.35) / 0.5, 0, 1)
    y0, y1 = f["y0"], f["y1"]
    band = np.clip(np.minimum((yy - y0) / 0.08, (y1 - yy) / 0.08), 0, 1)
    fogs.append((n, band, f.get("alpha", 0.35), f.get("speed", 0.03), np.array(f.get("color", [225, 228, 235]), np.float32)))

pcfg = cfg.get("petals")
petals = None
if pcfg:
    rng = np.random.default_rng(pcfg.get("seed", 1))
    k = pcfg.get("count", 40)
    depth = rng.random(k)  # 0 遠 → 1 近
    petals = dict(x=rng.random(k), y=rng.random(k), d=depth, ph=rng.random(k) * 6.28, rot=rng.random(k) * 180,
                  spin=(rng.random(k) - 0.5) * 120)


def draw_petals(t):
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    near = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    col = tuple(pcfg.get("color", [246, 176, 196]))
    base = pcfg.get("size", 0.010) * W
    sp = pcfg.get("speed", 0.07)
    for i in range(len(petals["x"])):
        d = petals["d"][i]
        s = base * (0.6 + 1.8 * d)
        y = (petals["y"][i] + t * sp * (0.5 + d) * W / H) % 1.1 - 0.05
        x = (petals["x"][i] + 0.02 * math.sin(t * 1.3 + petals["ph"][i]) + t * sp * 0.25) % 1.0
        ang = math.radians(petals["rot"][i] + petals["spin"][i] * t)
        pts = []
        for a in np.linspace(0, 2 * math.pi, 14, endpoint=False):
            px, py = s * math.cos(a), s * 0.55 * math.sin(a)
            pts.append((x * W + px * math.cos(ang) - py * math.sin(ang), y * H + px * math.sin(ang) + py * math.cos(ang)))
        target = near if d > 0.75 else lay
        dr = ImageDraw.Draw(target)
        al = int(140 + 70 * d)
        dr.polygon(pts, fill=col + (al,))
        # 花瓣中間亮一點、根部深一點，才不像平面圓片
        cx, cy = x * W, y * H
        inner = [(cx + (px - cx) * 0.55 + s * 0.15 * math.cos(ang), cy + (py - cy) * 0.55 + s * 0.15 * math.sin(ang)) for px, py in pts]
        light = tuple(min(255, c + 30) for c in col)
        dr.polygon(inner, fill=light + (al,))
        root = (cx - s * 0.8 * math.cos(ang), cy - s * 0.8 * math.sin(ang))
        dr.ellipse([root[0] - s * 0.18, root[1] - s * 0.18, root[0] + s * 0.18, root[1] + s * 0.18],
                   fill=tuple(int(c * 0.8) for c in col) + (al,))
    lay = lay.filter(ImageFilter.GaussianBlur(1.4))
    near = near.filter(ImageFilter.GaussianBlur(base * 0.5))
    return Image.alpha_composite(lay, near)


def draw_meteors(t):
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    any_ = False
    for m in cfg.get("meteor", []):
        p = (t - m["t"]) / m["dur"]
        if not (0 <= p <= 1.15):
            continue
        any_ = True
        fx, fy = m["from"]; tx, ty = m["to"]
        q = min(p, 1.0)
        hx, hy = (fx + (tx - fx) * q) * W, (fy + (ty - fy) * q) * H
        dx, dy = (tx - fx) * W, (ty - fy) * H
        L = math.hypot(dx, dy); ux, uy = dx / L, dy / L
        ln = m.get("len", 0.14) * W * min(1.0, p * 3)
        fade = 1.0 if p < 0.75 else max(0.0, 1 - (p - 0.75) / 0.4)
        col = tuple(m.get("color", [255, 250, 235]))
        d = ImageDraw.Draw(lay)
        steps = 40
        for s in range(steps):
            a0, a1 = s / steps, (s + 1) / steps
            al = int(255 * fade * (1 - a0) ** 1.6)
            wdt = max(1, int(m.get("width", 3) * (1 - a0 * 0.7)))
            d.line([(hx - ux * ln * a0, hy - uy * ln * a0), (hx - ux * ln * a1, hy - uy * ln * a1)], fill=col + (al,), width=wdt)
        r = m.get("width", 3) * 1.4
        d.ellipse([hx - r, hy - r, hx + r, hy + r], fill=(255, 255, 255, int(255 * fade)))
    if not any_:
        return None
    glow = lay.filter(ImageFilter.GaussianBlur(4))
    return Image.alpha_composite(glow, lay)


def over(frame, rgba):
    a = np.asarray(rgba, np.float32)
    al = a[..., 3:4] / 255
    return frame * (1 - al) + a[..., :3] * al


rd = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-i", src, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
wr = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                       "-r", f"{FPS}", "-i", "-", "-c:v", "libx264", "-crf", "17", "-pix_fmt", "yuv420p", dst], stdin=subprocess.PIPE)
n = 0
while True:
    buf = rd.stdout.read(W * H * 3)
    if len(buf) < W * H * 3:
        break
    t = n / FPS
    fr = np.frombuffer(buf, np.uint8).reshape(H, W, 3).astype(np.float32)
    for noise, band, alpha, speed, color in fogs:
        sh = int(round(t * speed * W)) % W
        m = (np.roll(noise, sh, axis=1) * band * alpha)[..., None]
        fr = fr * (1 - m) + color * m
    me = draw_meteors(t)
    if me is not None:
        fr = over(fr, me)
    if petals is not None:
        fr = over(fr, draw_petals(t))
    wr.stdin.write(np.clip(fr, 0, 255).astype(np.uint8).tobytes())
    n += 1
wr.stdin.close(); wr.wait(); rd.wait()
print(f"{n} 格 → {dst}")
