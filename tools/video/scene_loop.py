#!/usr/bin/env python3
"""把一張場景插畫做成無縫循環的背景影片（1920x1080、30fps，預設 30 秒）。不用 AI 影片模型，所以不會變形、不會冒出亂碼字。
適合長時間播放頻道（lo-fi、營火、黑膠、雨夜開車）、直播背景、早安圖動態版。

用法：
  ~/ai-studio/comfyui/.venv/bin/python -I scene_loop.py scene.json out.mp4 [--seconds 30]
  ~/ai-studio/comfyui/.venv/bin/python -I scene_loop.py scene.json --preview 秒數 out.png   # 先看單格，調座標
圖片：1920x1088（gen-batch 生的 16:9 圖，程式上下各裁 4px）或 1920x1080。座標一律用「原圖像素」。

scene.json 的效果（全部可選，同類可以放多個；範例見 examples/scene-loop/）：
  "image": "~/Desktop/AI素材/.../scene.png"
  "record":  [{"cx","cy","a","b"(標籤橢圓半徑),"revs":17,"spindle":[x,y,r],"static_light":true}]  黑膠標籤旋轉（反光不跟著轉）
  "rain":    {"box":[x0,y0,x1,y1],"count":220,"lum_max":110,"exclude":[[cx,cy,rx,ry]]}            暗的玻璃上流下的雨絲
  "glow":    [{"cx","cy","r"}]（+ "glow_base":0.035）                                            燈光微微呼吸
  "dust":    {"x":[x0,x1],"y":[y0,y1],"count":30}                                               光裡飄的浮塵
  "steam":   [{"x","y","h":180,"puffs":7,"cycles":10,"alpha":40}]                                杯子的熱氣
  "fire":    [{"cx","cy","rx","ry","amp":6,"light_r":600,"light_amp":0.07,"core_r":90}]          火焰往上流動＋火光閃爍
  "embers":  [{"x","y","h":320,"spread":50,"count":22}]                                          火星往上飄
  "sweep":   [{"passes":6,"width":500,"alpha":0.10,"color":[255,170,90]}]                       路燈光帶從左掃到右（夜間開車）
  "shimmer": [{"box":[x0,y0,x1,y1],"amp":2.0,"n":15}]                                            水面左右微微波動
  "breath":  [{"cx","cy","rx","ry","period":3.0,"amount":0.012}]                                 身體呼吸
  "tail":    [{"cx","cy","rx","ry","px","py","period":6.0,"deg":6}]                              尾巴繞根部擺動
  "ear":     [{"cx","cy","r","px","py","times":[7,21]}]                                          耳朵在指定秒數抖一下
所有週期都是整段長度的整數圈，所以最後一格接回第一格是無縫的（一小時影片用 ffmpeg -stream_loop 重複即可，見 longplay.py）。
經驗：同時會動的元素控制在 2–3 種，畫面比較穩、比較耐看；畫面裡有字（唱片標籤、儀表板）會跟著轉或被看出是亂碼。
"""
import json, math, os, subprocess, sys
import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image, ImageDraw, ImageFilter

cfg = json.load(open(sys.argv[1]))
FPS = 30
T = float(sys.argv[sys.argv.index("--seconds") + 1]) if "--seconds" in sys.argv else 30.0
N = int(round(FPS * T))
W, H = 1920, 1080
OFF = -4
_im = Image.open(os.path.expanduser(cfg["image"])).convert("RGB")
if _im.size == (1920, 1080):
    OFF = 0
    src = _im
elif _im.size == (1920, 1088):
    src = _im.crop((0, 4, 1920, 1084))
else:
    sys.exit(f"圖片要 1920x1088 或 1920x1080，現在是 {_im.size[0]}x{_im.size[1]}")
base = np.asarray(src).astype(np.float32)
base_t = torch.from_numpy(base).permute(2, 0, 1)[None]
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
gx, gy = torch.from_numpy(xx), torch.from_numpy(yy)
rng = np.random.default_rng(cfg.get("seed", 3))


def soft_ellipse(cx, cy, rx, ry, inner=0.6, outer=1.0, rot=0.0):
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    u = ((xx - cx) * c + (yy - cy) * s) / rx
    v = (-(xx - cx) * s + (yy - cy) * c) / ry
    d = np.sqrt(u * u + v * v)
    w = np.clip((outer - d) / (outer - inner), 0, 1)
    return torch.from_numpy(w * w * (3 - 2 * w))


def cyc(t, period):
    """t 秒時，週期 period 的相位 0..1（period 要整除 T 才無縫）"""
    return (t / period) % 1.0


# ---------- 變形類效果 ----------
deformers = []
for e in cfg.get("breath", []):
    e["_w"] = soft_ellipse(e["cx"], e["cy"] + OFF, e["rx"], e["ry"], 0.3, 1.0, e.get("rot", 0))
    deformers.append(("breath", e))
for e in cfg.get("tail", []):
    e["_w"] = soft_ellipse(e["cx"], e["cy"] + OFF, e["rx"], e["ry"], 0.5, 1.0, e.get("rot", 0))
    deformers.append(("tail", e))
for e in cfg.get("ear", []):
    e["_w"] = soft_ellipse(e["cx"], e["cy"] + OFF, e["r"], e["r"], 0.4, 1.0)
    deformers.append(("ear", e))


for e in cfg.get("fire", []):
    e["_w"] = soft_ellipse(e["cx"], e["cy"] + OFF, e["rx"], e["ry"], 0.25, 1.0)
    deformers.append(("fire", e))
for e in cfg.get("shimmer", []):
    x0, y0, x1, y1 = e["box"]
    m = np.zeros((H, W), np.float32); m[y0 + OFF:y1 + OFF, x0:x1] = 1
    m = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(e.get("feather", 25)))).astype(np.float32) / 255
    e["_w"] = torch.from_numpy(m)
    deformers.append(("shimmer", e))


def rot_disp(w, px, py, ang_deg):
    """以 (px,py) 為軸旋轉 ang 度的反向取樣位移，乘上權重 w"""
    a = math.radians(ang_deg)
    c, s = math.cos(a), math.sin(a)
    rx_, ry_ = gx - px, gy - py
    sx = px + c * rx_ + s * ry_
    sy = py - s * rx_ + c * ry_
    return w * (gx - sx), w * (gy - sy)


def warped(t):
    if not deformers:
        return base
    dx = torch.zeros_like(gx)
    dy = torch.zeros_like(gy)
    for kind, e in deformers:
        if kind == "breath":
            p = cyc(t, e.get("period", 3.0))
            # 吸氣較慢、吐氣較快
            k = (0.5 - 0.5 * math.cos(2 * math.pi * p)) * e.get("amount", 0.012)
            ax, ay = e["cx"], e["cy"] + OFF
            dx += e["_w"] * (gx - ax) * k * e.get("x_ratio", 0.6)
            dy += e["_w"] * (gy - ay) * k
        elif kind == "tail":
            p = cyc(t, e.get("period", 6.0))
            ang = e.get("deg", 6.0) * math.sin(2 * math.pi * p) + e.get("deg2", 2.0) * math.sin(4 * math.pi * p + 1.0)
            ddx, ddy = rot_disp(e["_w"], e["px"], e["py"] + OFF, ang)
            dx += ddx
            dy += ddy
        elif kind == "fire":
            tt = t / T
            a = e.get("amp", 6.0)
            up = torch.clamp((e["cy"] + OFF - gy) / e["ry"] + 0.6, 0, 1.6)  # 越往火焰頂端晃越大
            ph1 = 2 * math.pi * e.get("n1", 47) * tt
            ph2 = 2 * math.pi * e.get("n2", 61) * tt
            dx += e["_w"] * up * a * (0.6 * torch.sin(gy * 0.045 + ph1) + 0.4 * torch.sin(gy * 0.09 - gx * 0.02 + ph2))
            dy += e["_w"] * up * a * 0.8 * (0.5 + 0.5 * torch.sin(gy * 0.06 + ph2 + gx * 0.01))
        elif kind == "shimmer":
            tt = t / T
            dx += e["_w"] * e.get("amp", 2.0) * torch.sin(gy * e.get("ky", 0.25) + 2 * math.pi * e.get("n", 15) * tt)
        elif kind == "ear":
            ang = 0.0
            for t0 in e.get("times", [7.0, 21.0]):
                u = (t - t0) / 0.35
                if 0 <= u <= 1:
                    ang += e.get("deg", 10.0) * math.sin(math.pi * u) * math.sin(3 * math.pi * u)
            if ang:
                ddx, ddy = rot_disp(e["_w"], e["px"], e["py"] + OFF, ang)
                dx += ddx
                dy += ddy
    grid = torch.stack([(gx - dx) / (W - 1) * 2 - 1, (gy - dy) / (H - 1) * 2 - 1], -1)[None]
    out = F.grid_sample(base_t, grid, mode="bicubic", padding_mode="border", align_corners=True)
    return out[0].permute(1, 2, 0).numpy()


# ---------- 黑膠 ----------
records = []
for r in cfg.get("record", []):
    LCX, LCY, LA, LB, PAD = r["cx"], r["cy"] + OFF, r["a"], r["b"], 3
    box = (LCX - LA - PAD, LCY - LB - PAD, LCX + LA + PAD, LCY + LB + PAD)
    lab = src.crop(box)
    if r.get("spindle"):  # 先把轉軸塗掉，最後再貼回去
        sx, sy, sr = r["spindle"][0] - box[0], r["spindle"][1] + OFF - box[1], r["spindle"][2]
        arr = np.asarray(lab).copy()
        col = np.median(arr[max(0, sy - 3):sy + 3, min(arr.shape[1] - 1, sx + sr + 4):sx + sr + 14].reshape(-1, 3), 0)
        m = Image.new("L", lab.size, 0)
        ImageDraw.Draw(m).ellipse((sx - sr - 2, sy - sr * 2.5, sx + sr + 2, sy + sr + 2), fill=255)
        m = np.asarray(m.filter(ImageFilter.GaussianBlur(2))).astype(np.float32)[..., None] / 255
        lab = Image.fromarray((arr * (1 - m) + col * m).astype(np.uint8))
        sp = src.crop((r["spindle"][0] - sr - 2, r["spindle"][1] + OFF - int(sr * 2.5), r["spindle"][0] + sr + 2, r["spindle"][1] + OFF + sr + 2)).convert("RGBA")
        spm = Image.new("L", sp.size, 0)
        ImageDraw.Draw(spm).rounded_rectangle((1, 1, sp.size[0] - 2, sp.size[1] - 2), 3, fill=255)
        sp.putalpha(spm.filter(ImageFilter.GaussianBlur(1)))
        r["_sp"] = (sp, (r["spindle"][0] - sr - 2, r["spindle"][1] + OFF - int(sr * 2.5)))
    circ = lab.resize((2 * (LA + PAD), 2 * (LA + PAD)), Image.LANCZOS)
    if r.get("marks"):  # 在標籤上加淡淡的印刷紋（像小字和標誌），讓轉動看得出來
        cd = ImageDraw.Draw(circ, "RGBA")
        C, R = LA + PAD, LA
        ink = tuple(r.get("ink", [245, 215, 180])) + (r.get("ink_alpha", 110),)
        for k in range(14):
            a0 = 200 + k * 7
            cd.arc((C - R * 0.62, C - R * 0.62, C + R * 0.62, C + R * 0.62), a0, a0 + 4, fill=ink, width=max(2, R // 40))
        cd.rounded_rectangle((C - R * 0.30, C - R * 0.50, C + R * 0.30, C - R * 0.43), 3, fill=ink)
        cd.rounded_rectangle((C - R * 0.18, C - R * 0.38, C + R * 0.18, C - R * 0.33), 3, fill=ink)
        cd.ellipse((C + R * 0.48, C - R * 0.06, C + R * 0.60, C + R * 0.06), fill=ink)
    em = Image.new("L", ((2 * LA) * 4, (2 * LB) * 4), 0)
    ImageDraw.Draw(em).ellipse((4, 4, 8 * LA - 4, 8 * LB - 4), fill=255)
    em = em.resize((2 * LA, 2 * LB), Image.LANCZOS)
    full = Image.new("L", lab.size, 0)
    full.paste(em, (PAD, PAD))
    r.update(_orig=src.crop(box), _circ=circ, _mask=full.filter(ImageFilter.GaussianBlur(r.get("feather", 1.0))), _pos=(box[0], box[1]), _size=lab.size)
    records.append(r)

# ---------- 雨 ----------
rain_cfg = cfg.get("rain")
if rain_cfg:
    x0, y0, x1, y1 = rain_cfg["box"]
    y0 += OFF
    y1 += OFF
    rm = np.zeros((H, W), np.float32)
    rm[max(0, y0):y1, x0:x1] = 1
    if rain_cfg.get("dark_only", True):  # 只畫在暗的玻璃上，避開窗框、盆栽
        lum = base @ np.array([0.3, 0.59, 0.11], np.float32)
        rm *= (lum < rain_cfg.get("lum_max", 110)).astype(np.float32)
    for ex in rain_cfg.get("exclude", []):  # 例如貓的身體
        rm *= 1 - soft_ellipse(ex[0], ex[1] + OFF, ex[2], ex[3], 0.85, 1.15).numpy()
    rm = np.asarray(Image.fromarray((rm * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(2))).astype(np.float32)[..., None] / 255
    RH = (y1 - y0) + 60
    drops = [(rng.uniform(x0, x1), rng.uniform(0, RH), int(rng.integers(rain_cfg.get("kmin", 25), rain_cfg.get("kmax", 45))),
              rng.uniform(10, 26), rng.uniform(0.18, 0.45)) for _ in range(rain_cfg.get("count", 220))]

GLOW = None
for g in cfg.get("glow", []):
    gg = np.exp(-((xx - g["cx"]) ** 2 + (yy - g["cy"] - OFF) ** 2) / (2 * g["r"] ** 2))[..., None] * np.array([255, 195, 125], np.float32)
    GLOW = gg if GLOW is None else GLOW + gg
dust = [(rng.uniform(*cfg["dust"]["x"]), rng.uniform(*cfg["dust"]["y"]), rng.uniform(10, 50), rng.uniform(8, 30),
         int(rng.integers(1, 3)), rng.uniform(0, 6.28), rng.uniform(1.0, 2.2)) for _ in range(cfg["dust"].get("count", 30))] if cfg.get("dust") else []
FL = []
for f in cfg.get("fire", []):
    m = np.exp(-((xx - f["cx"]) ** 2 + (yy - f["cy"] - OFF) ** 2) / (2 * f.get("light_r", 600) ** 2))[..., None]
    core = np.exp(-((xx - f["cx"]) ** 2 + (yy - f["cy"] - OFF) ** 2) / (2 * f.get("core_r", 90) ** 2))[..., None] * np.array([255, 150, 60], np.float32)
    FL.append((f, m.astype(np.float32), core.astype(np.float32)))


def flick(tt, seed=0):
    """整數圈數的正弦加總，-1..1，週期剛好是整段"""
    ns, ph = (31, 47, 73, 97), (0.3, 1.7, 2.9, 4.1)
    return sum(math.sin(2 * math.pi * n * tt + p + seed) * w for n, p, w in zip(ns, ph, (0.4, 0.3, 0.2, 0.1)))


EM = []
for e in cfg.get("embers", []):
    for _ in range(e.get("count", 22)):
        EM.append((e, rng.uniform(-e.get("spread", 50), e.get("spread", 50)), rng.uniform(0, 1), int(rng.integers(e.get("kmin", 8), e.get("kmax", 15))),
                   rng.uniform(1.2, 2.6), rng.uniform(0, 6.28), rng.uniform(8, 30)))
grains = [rng.normal(0, 1, (H, W, 1)).astype(np.float32) for _ in range(10)]  # 10 整除 900


def frame(i):
    t = i / FPS
    tt = i / N
    out = warped(t)
    if rain_cfg:
        rain = Image.new("L", (W, H), 0)
        d = ImageDraw.Draw(rain)
        for x, yv, k, ln, a in drops:
            # k 是整個循環內落下的圈數（整數），速度 = k*RH/T
            y = y0 - 30 + (yv + k * RH * tt) % RH
            d.line((x, y, x - 1, y + ln), fill=int(255 * a), width=2)
        ra = np.asarray(rain.filter(ImageFilter.GaussianBlur(0.8))).astype(np.float32)[..., None] / 255 * rm
        out = out * (1 - ra * 0.7) + np.array([220, 228, 240], np.float32) * ra * 0.7
    if GLOW is not None:
        out = out + GLOW * (cfg.get("glow_base", 0.035) + 0.012 * math.sin(2 * math.pi * tt * 5))
    for f, m, core in FL:
        fv = flick(tt, f.get("seed", 0))
        out = out * (1 + m * f.get("light_amp", 0.07) * fv) + core * (f.get("core_base", 0.10) + f.get("core_amp", 0.05) * fv)
    for sw in cfg.get("sweep", []):
        wdt = sw.get("width", 500)
        pos = -wdt + ((tt * sw.get("passes", 6)) % 1.0) * (W + 2 * wdt)
        band = np.exp(-((xx[:1] - pos) ** 2) / (2 * (wdt / 2.5) ** 2))[..., None]
        out = out + band * np.array(sw.get("color", [255, 170, 90]), np.float32) * sw.get("alpha", 0.10)
    img = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).convert("RGBA")
    if EM:
        el = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ed = ImageDraw.Draw(el)
        for e, ox, p0, k, rr, ph, sway in EM:
            pp = (p0 + k * tt) % 1.0
            x = e["x"] + ox * (1 + pp) + sway * math.sin(2 * math.pi * pp * 2 + ph)
            y = e["y"] + OFF - pp * e.get("h", 320)
            al = int(255 * math.sin(math.pi * min(1.0, pp * 1.4)) ** 1.2 * (1 - pp) * e.get("alpha", 0.9))
            ed.ellipse((x - rr, y - rr, x + rr, y + rr), fill=(255, 190, 90, max(0, al)))
        img.alpha_composite(el.filter(ImageFilter.GaussianBlur(0.8)))
    img = img
    for r in records:
        ang = 360.0 * r.get("revs", 17) * tt
        im = r["_circ"].rotate(-ang, resample=Image.BICUBIC).resize(r["_size"], Image.LANCZOS)
        if r.get("static_light"):
            # 反光不跟著轉：保留旋轉後的細節（紋路、標籤字），但亮暗分布用原圖的
            rad = r.get("light_blur", 30)
            a_rot = np.asarray(im).astype(np.float32)
            a_lo = np.asarray(im.filter(ImageFilter.GaussianBlur(rad))).astype(np.float32)
            a_org = np.asarray(r["_orig"].filter(ImageFilter.GaussianBlur(rad))).astype(np.float32)
            im = Image.fromarray(np.clip(a_rot - a_lo + a_org, 0, 255).astype(np.uint8))
        im = im.convert("RGBA")
        im.putalpha(r["_mask"])
        img.alpha_composite(im, r["_pos"])
        if "_sp" in r:
            img.alpha_composite(*r["_sp"])
        for kx0, ky0, kx1, ky1 in r.get("keep", []):
            patch = src.crop((kx0, ky0 + OFF, kx1, ky1 + OFF)).convert("RGBA")
            km = Image.new("L", patch.size, 0)
            ImageDraw.Draw(km).rounded_rectangle((2, 2, patch.size[0] - 3, patch.size[1] - 3), 4, fill=255)
            patch.putalpha(km.filter(ImageFilter.GaussianBlur(1.5)))
            img.alpha_composite(patch, (kx0, ky0 + OFF))
    for st in cfg.get("steam", []):
        sl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sd = ImageDraw.Draw(sl)
        n = st.get("puffs", 7)
        for j in range(n):
            ph = j / n
            pp = (tt * st.get("cycles", 10) + ph) % 1.0
            y = st["y"] + OFF - pp * st.get("h", 180)
            x = st["x"] + 14 * math.sin(2 * math.pi * (pp * 1.3 + ph * 3))
            rad = st.get("r0", 10) + pp * st.get("grow", 26)
            sd.ellipse((x - rad, y - rad, x + rad, y + rad), fill=(255, 250, 244, int(st.get("alpha", 40) * math.sin(math.pi * pp) ** 1.5)))
        img.alpha_composite(sl.filter(ImageFilter.GaussianBlur(st.get("blur", 12))))
    if dust:
        du = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        dd = ImageDraw.Draw(du)
        for x, y, ax, ay, m, ph, rr in dust:
            a = 2 * math.pi * m * tt + ph
            px, py = x + ax * math.cos(a), y + ay * math.sin(2 * a)
            al = int(70 + 50 * math.sin(2 * math.pi * 6 * tt + ph))
            dd.ellipse((px - rr, py - rr, px + rr, py + rr), fill=(255, 236, 205, al))
        img.alpha_composite(du.filter(ImageFilter.GaussianBlur(1.2)))
    o = np.asarray(img.convert("RGB")).astype(np.float32) + grains[i % 10] * 2.0
    return np.clip(o, 0, 255).astype(np.uint8)


if __name__ == "__main__":
    if "--preview" in sys.argv:
        k = sys.argv.index("--preview")
        Image.fromarray(frame(int(float(sys.argv[k + 1]) * FPS))).save(sys.argv[k + 2])
        sys.exit(0)
    if len(sys.argv) < 3 or sys.argv[2].startswith("--"):
        sys.exit("用法：scene_loop.py scene.json out.mp4 [--seconds 30]")
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                          "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                          sys.argv[2]], stdin=subprocess.PIPE)
    for i in range(N):
        p.stdin.write(frame(i).tobytes())
    p.stdin.close()
    sys.exit(p.wait())
