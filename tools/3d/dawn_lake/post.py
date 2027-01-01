"""後製：EXR → PNG。用法 post.py 輸入夾 輸出夾 [i n]"""
import sys, os, glob, math
import numpy as np, OpenImageIO as oi
LUM = np.array([.2126, .7152, .0722], np.float32)
def rd(p): return np.nan_to_num(oi.ImageBuf(p).get_pixels(oi.FLOAT)[..., :3])
def g1(n, s): x = np.arange(-n, n + 1); k = np.exp(-x * x / (2 * s * s)); return (k / k.sum()).astype(np.float32)
def blur(a, s):
    n = max(1, int(s * 2.6)); k = g1(n, s)
    for ax in (0, 1):
        p = [(0, 0)] * 3; p[ax] = (n, n); b = np.pad(a, p, mode="edge"); o = np.zeros_like(a)
        for i, w in enumerate(k): o += w * (b[i:i + a.shape[0]] if ax == 0 else b[:, i:i + a.shape[1]])
        a = o
    return a
def down(a, f): h, w = a.shape[0] // f * f, a.shape[1] // f * f; return a[:h, :w].reshape(h // f, f, w // f, f, 3).mean((1, 3))
def up(a, H, W):
    y = np.clip((np.arange(H) + .5) * a.shape[0] / H - .5, 0, a.shape[0] - 1); x = np.clip((np.arange(W) + .5) * a.shape[1] / W - .5, 0, a.shape[1] - 1)
    i, j = np.minimum(y.astype(int), a.shape[0] - 2), np.minimum(x.astype(int), a.shape[1] - 2); p, q = (y - i)[:, None, None].astype(np.float32), (x - j)[None, :, None].astype(np.float32)
    return (a[i][:, j] * (1 - q) + a[i][:, j + 1] * q) * (1 - p) + (a[i + 1][:, j] * (1 - q) + a[i + 1][:, j + 1] * q) * p
def film(x):                                                     # 柔和的底片曲線，亮部往白收、不死白
    x = np.maximum(x, 0); a, b, c, d, e = 2.51, .03, 2.43, .59, .14; x = x * .72; return np.clip(x * (a * x + b) / (x * (c * x + d) + e), 0, 1)
def srgb(x): return np.where(x < .0031308, x * 12.92, 1.055 * np.maximum(x, 1e-6) ** (1 / 2.4) - .055)
def sat(c, s): l = (c @ LUM)[..., None]; return l + (c - l) * s
def shafts(c, sun, k):
    """光束：從太陽往外拉的放射模糊，樹會擋出一道道影子。"""
    s = down(np.minimum(c, 4.), k); h, w = s.shape[:2]; m = np.maximum(s - .55, 0); m[int(np.clip((sun[1] + .065) * h, 0, h)):] = 0; y, x = np.mgrid[0:h, 0:w].astype(np.float32); o = np.zeros_like(m); wt = 0
    for i in range(48):
        q = 1 - i / 48 * .62; a = .965 ** i; j = np.clip(sun[1] * h + (y - sun[1] * h) * q, 0, h - 1).astype(int); l = np.clip(sun[0] * w + (x - sun[0] * w) * q, 0, w - 1).astype(int); o += a * m[j, l]; wt += a
    return blur(o / wt, 1.2)
def cool(c, a):
    """冷暖對比：暗部往藍綠推，亮部不動。"""
    w = np.exp(-np.maximum(c @ LUM, 0) / .16)[..., None] * a; return c * (1 + w * np.array([-.40, -.03, .42], np.float32))
def grade(c, L, f, sun=None):
    H, W = c.shape[:2]
    if L <= 3: return np.clip(srgb(np.clip(c, 0, 1) if L == 0 else film(sat(c, 1.04) * 1.40)), 0, 1)
    if L == 4: return np.clip(srgb(film(sat(c, 1.05) * 1.02)), 0, 1)
    if L == 5: return np.clip(srgb(film(cool(c, .6) * .95)), 0, 1)
    k = max(1, W // 270); s = down(np.minimum(c, 30.), k); hi = np.maximum(s - 1.1, 0); u = s.shape[1] / 270
    bl = .10 * blur(hi, 2 * u) + .07 * blur(hi, 7 * u) + .055 * blur(hi, 22 * u)
    if sun and sun[2] > 0 and -.3 < sun[0] < 1.3 and -.3 < sun[1] < 1.3: c = c + .22 * min(max((sun[0] + .3) / .4, 0), max((1.3 - sun[0]) / .4, 0), 1) * up(shafts(c, sun, k), H, W) * np.array([1, .80, .58], np.float32)
    c = c + up(bl, H, W); hz = blur(s, 5 * u); c = c * .93 + up(hz, H, W) * .07                       # 光暈＋一點柔化
    c = cool(c, .9)
    c = sat(c, 1.05) * np.array([1.02, .99, .985], np.float32); l = np.clip(c @ LUM, 0, 1)[..., None]
    c = c + (1 - l) ** 6 * np.array([.0005, .0025, .0055], np.float32)                                # 暗部帶一點藍綠
    y, x = np.mgrid[0:H, 0:W]; v = 1 - .30 * np.clip(np.hypot((x / W - .5) * .9, y / H - .5) / .7, 0, 1) ** 2.4
    o = srgb(film(c * v[..., None].astype(np.float32) * .98)); r = np.random.default_rng(f); n = r.normal(0, 1, (H, W)).astype(np.float32)
    return np.clip(o + (n * .011 * (1 - .6 * (o @ LUM)))[..., None], 0, 1)
def save(p, a): b = oi.ImageBuf(oi.ImageSpec(a.shape[1], a.shape[0], 3, oi.UINT8)); b.set_pixels(oi.ROI(), a.astype(np.float32).copy()); b.write(p)
if __name__ == "__main__":
    a, b = sys.argv[1:3]; i, n = (int(sys.argv[3]), int(sys.argv[4])) if len(sys.argv) > 4 else (0, 1); os.makedirs(b, exist_ok=True)
    for p in sorted(glob.glob(a + "/*.exr"))[i::n]:
        q = os.path.basename(p)[:-4]; o = b + "/" + q + ".png"
        if os.path.exists(o) and os.path.getmtime(o) > os.path.getmtime(p): continue
        L = int(q.split("_L")[1]); save(o, grade(rd(p), L, int(q[1:].split('_')[0]), [float(v) for v in open(p[:-4] + '.sun').read().split()] if os.path.exists(p[:-4] + '.sun') else None))
