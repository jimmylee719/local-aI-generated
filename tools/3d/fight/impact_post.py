"""後製：光暈、集中線、打中的衝擊格＋星芒、暗角、顆粒、音效。
~/ai-studio/comfyui/.venv/bin/python -I impact_post.py 影格資料夾 輸出.mp4 [音效資料夾]
影格資料夾要有 f0000.png… 和 hit.json（punch_shot.py 會寫）。音效資料夾預設 AI_OUTPUT/sfx/fight，
需要 knife_swish、whoosh_heavy、punch_body、boom_heavy 四個 .wav（可用 earshot 做）；缺檔就出無聲影片並說明。"""
import glob, json, math, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
D, OUT = sys.argv[1], sys.argv[2]
M = json.load(open(f"{D}/hit.json")); FPS, HIT = M["fps"], M["hit"]
F = sorted(glob.glob(f"{D}/f*.png")); W, H = Image.open(F[0]).size
SFX = (sys.argv[3] if len(sys.argv) > 3 else os.path.expanduser(os.environ.get("AI_OUTPUT", "~/Desktop/AI素材")) + "/sfx/fight").rstrip("/") + "/"
MISS = [n for n in ("knife_swish", "whoosh_heavy", "punch_body", "boom_heavy") if not os.path.exists(f"{SFX}{n}.wav")]
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
vig = 1 - .34 * np.clip((((xx / W - .5) / .72)**2 + ((yy / H - .5) / .66)**2) - .25, 0, 1)[..., None]
def rays(cx, cy, n, inner, wid, seed, blur):
    r = np.random.default_rng(seed); im = Image.new("L", (W, H)); d = ImageDraw.Draw(im); R = W * 1.3
    for _ in range(n):
        a, q, w = r.uniform(0, 6.283), W * inner * r.uniform(.8, 1.5), wid * r.uniform(.3, 1)
        d.polygon([(cx + q * math.cos(a), cy + q * math.sin(a)), (cx + R * math.cos(a - w), cy + R * math.sin(a - w)), (cx + R * math.cos(a + w), cy + R * math.sin(a + w))], fill=255)
    return np.asarray(im.filter(ImageFilter.GaussianBlur(blur)), np.float32)[..., None] / 255
def star(cx, cy, rad, seed):
    r = np.random.default_rng(seed); im = Image.new("L", (W, H)); p = []; n = 22
    for k in range(n * 2):
        a = math.pi * k / n + r.uniform(-.05, .05); q = rad * (r.uniform(.55, 1.15) if k % 2 else r.uniform(.16, .24))
        p.append((cx + q * math.cos(a), cy + q * .82 * math.sin(a)))
    ImageDraw.Draw(im).polygon(p, fill=255)
    return np.asarray(im.filter(ImageFilter.GaussianBlur(W / 900)), np.float32)[..., None] / 255
enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "15", "-pix_fmt", "yuv420p", OUT + ".v.mp4"], stdin=subprocess.PIPE)
hk = round(HIT * FPS)
for f in F:
    i = int(os.path.basename(f)[1:5]); t = i / FPS; im = Image.open(f).convert("RGB"); a = np.asarray(im, np.float32) / 255
    cx, cy = M["pts"][i][0] * W, M["pts"][i][1] * H
    small = im.resize((W // 4, H // 4), Image.BILINEAR); b = np.asarray(small, np.float32) / 255
    b = np.clip(b - .80, 0, 1) * 1.6; g = sum(np.asarray(Image.fromarray((np.clip(b, 0, 1) * 255).astype("uint8")).filter(ImageFilter.GaussianBlur(s)).resize((W, H), Image.BILINEAR), np.float32) / 255 for s in (W / 320, W / 90)) * .42
    a = a + g * (1 - a * .6)
    u = (t - (HIT - .13)) / .13                                     # 出拳那幾格：淡淡的集中線
    if 0 < u < 1:
        a = a + rays(cx, cy, 60, .30, .010, i, 1.2) * .30 * u
    k = t - HIT; j = i - hk; flash = max(1, round(FPS / 30))
    if 0 <= j < flash:                                               # 衝擊格：藍黑底＋白星芒＋人物剪影
        l = a.mean(2, keepdims=True); l = np.clip((l - .42) * 7, 0, 1)
        ink = np.array([.035, .02, .09], np.float32) * (1 - l) + np.array([1, .93, .80], np.float32) * l
        s = star(cx, cy, W * .30, 3); a = ink * (1 - s) + s * np.array([1, .96, .9], np.float32)
        r = rays(cx, cy, 34, .22, .035, 5, .8); a = np.abs(a - r * .9)
    elif flash <= j and k < .12:
        q = (k - flash / FPS) / .085; s = star(cx, cy, W * (.17 + .10 * q), 11 + j // flash); q = max(0, 1 - q)
        a = a + s * q * np.array([1, .72, .34], np.float32) * .95 + rays(cx, cy, 70, .26, .014, 40 + j // flash, 1.) * .38 * q
    if flash <= j < flash * 5:                                       # 色散
        o = int(W * .0035 * (1 - (j - flash) / (flash * 4))); a = np.stack([np.roll(a[..., 0], o, 1), a[..., 1], np.roll(a[..., 2], -o, 1)], 2)
    a = np.clip(a * vig, 0, 1); a = a + .10 * (a - .5) * (1 - np.abs(2 * a - 1)); a += np.random.default_rng(i).normal(0, .010, (H, W, 1)).astype("float32")
    enc.stdin.write((np.clip(a, 0, 1) * 255 + .5).astype("uint8").tobytes())
enc.stdin.close(); enc.wait()
if MISS:
    os.replace(OUT + ".v.mp4", OUT); print("無聲影片：", SFX, "缺", MISS); sys.exit()
SR = 48000
def wav(n):
    return np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", SFX + n, "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"], capture_output=True).stdout, np.float32).copy()
L = int(len(F) / FPS * SR); mix = np.zeros(L + SR * 4, np.float32)
def put(x, t, g):
    p = int(np.abs(x).argmax()); s = int(t * SR) - p; x = x[max(0, -s):]; s = max(0, s); n = min(len(x), len(mix) - s); mix[s:s + n] += x[:n] * g / (np.abs(x).max() + 1e-6)
put(wav("knife_swish.wav"), .60, .22); put(wav("whoosh_heavy.wav"), HIT - .07, .55); put(wav("punch_body.wav"), HIT, .95); put(wav("boom_heavy.wav"), HIT + .05, .55)
x = wav("whoosh_heavy.wav"); y = np.interp(np.arange(0, len(x), .33), np.arange(len(x)), x).astype("float32"); put(y, HIT + .75, .26)
mix = np.tanh(mix[:L] * 1.05) * .89; e = int(.25 * SR); mix[-e:] *= np.linspace(1, 0, e); mix.tofile(OUT + ".f32")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", OUT + ".v.mp4", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", OUT + ".f32", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", OUT], check=True)
os.remove(OUT + ".v.mp4"); os.remove(OUT + ".f32"); print("ok", len(F), W, H, FPS, "peak %.2f" % np.abs(mix).max())
