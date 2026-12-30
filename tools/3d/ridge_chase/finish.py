"""疊標籤、波形列 → 影片。用法：finish.py 後製PNG資料夾 輸出.mp4 [音軌資料夾]"""
import sys, os, subprocess, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont
P, OUT = sys.argv[1], sys.argv[2]; AU = sys.argv[3] if len(sys.argv) > 3 else None
STEP = int(os.environ.get("STEP", 1)); FPS = 24; N = 607; VFX = os.environ.get("VFX", "RENDER + VFX")      # 寫實版設 VFX="AI REALISM"
W, H = Image.open(f"{P}/f_0000.png").size; k = W / 1280
F = lambda s, i=0: ImageFont.truetype("/System/Library/Fonts/Avenir Next.ttc", int(s * k), index=i)
LAB = [(1.86, 3.05, "3D MESH", 0), (3.05, 4.34, "3D CLAY", 0), (4.34, 5.54, "3D RENDER", 0), (5.54, 6.86, "DEPTH + MASK", 0), (6.86, 8.60, VFX, 1), (9.14, 10.2, "3D CLAY", 0), (10.2, 11.36, "3D RENDER", 0), (11.36, 12.28, VFX, 1), (12.28, 13.4, "DEPTH + MASK", 0), (13.4, 15.0, VFX, 1), (15.4, 16.86, "3D RENDER", 0), (16.86, 18.08, "3D CLAY", 0), (18.08, 19.56, "DEPTH + MASK", 0), (19.56, 21.2, VFX, 1), (21.5, 24.8, "SOUND DESIGN", 1)]
f1 = F(17.5, 0); f2 = F(12.5, 0); LIME = (199, 255, 56)
def env(p, n=150):
    if not AU or not os.path.exists(f"{AU}/{p}.wav"): return np.full(n, .3)
    w = wave.open(f"{AU}/{p}.wav"); a = np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1, w.getnchannels()).mean(1) / 32768; r = w.getframerate(); a = a[int(21.5 * r):int(25.2 * r)]
    e = np.array([np.sqrt((q ** 2).mean()) for q in np.array_split(a, n)]); return np.clip(e / (np.percentile(e, 97) + 1e-9), .04, 1) ** 1.25
ROWS = [("MUSIC", LIME, env("music")), ("SFX", (238, 238, 238), env("sfx")), ("WIND", (255, 138, 61), env("wind"))]
cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS / STEP), "-i", "-"]
if AU: cmd += ["-i", f"{AU}/mix.wav", "-af", "volume=-2dB", "-c:a", "aac", "-b:a", "256k", "-shortest"]
p = subprocess.Popen(cmd + ["-c:v", "libx264", "-crf", "16", "-preset", "medium", "-pix_fmt", "yuv420p", "-movflags", "+faststart", OUT], stdin=subprocess.PIPE)
for f in range(0, N, STEP):
    t = f / FPS; im = Image.open(f"{P}/f_{f:04d}.png").convert("RGB"); d = ImageDraw.Draw(im, "RGBA")
    a = min(1, max(0, (t - 21.45) / .25)) * min(1, max(0, (24.95 - t) / .25))
    if a > 0:
        g = np.zeros((H, W, 4), np.uint8); y = np.arange(H) / H; g[..., 3] = (np.clip((y - .60) / .16, 0, 1) * 225 * a)[:, None]; im.paste(Image.new("RGB", (W, H), (8, 8, 9)), (0, 0), Image.fromarray(g[..., 3])); d = ImageDraw.Draw(im, "RGBA")
        x0, x1 = 142 * k, 1256 * k; ph = x0 + (x1 - x0) * np.clip((t - 21.5) / 3.7, 0, 1)
        for r, (nm, c, e) in enumerate(ROWS):
            cy = (548 + 59 * r) * k; d.text((20 * k, cy), nm, font=f2, fill=(*c, int(255 * a)), anchor="lm"); n = len(e)
            for i, v in enumerate(e):
                x = x0 + (x1 - x0) * i / (n - 1); hh = max(1.5, 24 * v) * k; d.rounded_rectangle((x - 1.6 * k, cy - hh, x + 1.6 * k, cy + hh), 1.6 * k, fill=(*c, int((255 if x < ph else 85) * a)))
        d.line((ph, 520 * k, ph, 696 * k), fill=(255, 255, 255, int(235 * a)), width=max(1, int(2 * k)))
    for t0, t1, s, lime in LAB:
        if t0 <= t < t1:
            a = min(1, (t - t0) / .10) if (t0 in (1.86, 9.14, 15.4, 21.5)) else 1.; a *= min(1, (t1 - t) / .30) if t1 in (8.60, 15.0, 21.2, 24.8) else 1.
            w = d.textlength(s, font=f1); x, y = 20 * k, 20 * k; d.rounded_rectangle((x, y, x + w + 24 * k, y + 37 * k), 6 * k, fill=(*(LIME if lime else (16, 17, 18)), int((250 if lime else 225) * a))); d.text((x + 12 * k, y + 19 * k), s, font=f1, fill=(*((14, 16, 10) if lime else (255, 255, 255)), int(255 * a)), anchor="lm")
    p.stdin.write(im.tobytes())
p.stdin.close(); p.wait(); print("完成", OUT)
