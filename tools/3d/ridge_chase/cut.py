"""寫實版合成：掃描轉場、分層畫面照 v4，成品畫面換成 AI 寫實影格"""
import sys, os, json; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import numpy as np, OpenImageIO as oi
from post import *
from segs import SEG, XF
GR = json.load(open(HERE + "/film/grade.json")) if os.path.exists(HERE + "/film/grade.json") else {}
def _rd(g, f):
    y = oi.ImageBuf(f"{HERE}/film/post/{g}/b_{f:04d}.png").get_pixels(oi.FLOAT)[..., :3]; q = GR.get(g)
    if q: y = np.clip(y * np.array(q["gain"]) + np.array(q["off"]), 0, 1)
    return y
def real(f, fno):
    """真實版畫面：依段落取格，接點交叉淡化，加一致的反差、暗角、顆粒"""
    y = None
    for a, b, f0, f1 in XF:
        if f0 <= f <= f1: k = (f - f0 + 1) / (f1 - f0 + 2); y = _rd(a, f) * (1 - k) + _rd(b, f) * k
    if y is None:
        g = [k for k, v in SEG.items() if f in v and not any((k == a and f > f1) or (k == b and f < f0) for a, b, f0, f1 in XF)][0]; y = _rd(g, f)
    H, W_ = y.shape[:2]; Y, X = np.mgrid[0:H, 0:W_]; vg = 1 - .14 * ss(.45, 1.1, np.hypot((X / W_ - .5) * 1.5, (Y / H - .5) * 1.5)); g = np.random.default_rng(fno).normal(0, .010, (H // 2, W_ // 2, 1)); return y * vg[..., None] + up(g, H, W_) * (1.2 - y)
def compose(f, D):
    t = f / FPS; src = f; frz = 48 <= f <= 188
    if frz: src = 48
    a, b, k, d = state(t); c, z, m = load(f"{D}/base_{src:04d}.exr"); H, W_ = z.shape; o = json.load(open(f"{D}/m_{src:04d}.json"))

    def view(n):
        if n == "vfx": return real(src, f)
        if n == "raw": return raw(c)
        if n == "depth": return depthview(z, m)
        q = load(f"{D}/{n}_{src:04d}.exr")[0]; return clayview(q) if n == "clay" else wireview(q)
    out = view(a)
    if b:
        X = np.arange(W_)[None] / W_; Y = np.arange(H)[:, None] / H; e = k * k * (3 - 2 * k) * .5 + k * .5; p = -.08 + 1.16 * (e if d > 0 else 1 - e); dd = (X + .075 * (Y - .5) * 1.) - p
        n = view(b); w = ss(-.0008, .0008, dd if d < 0 else -dd)[..., None]; out = out * (1 - w) + n * w; ln = np.exp(-(dd / .0011) ** 2)[..., None]; gl = np.exp(-np.abs(dd) / .010)[..., None] * .42
        out = out * (1 - ln) + np.array([.86, 1., .22]) * ln + gl * np.array([.62, .95, .08])
    return np.clip(out, 0, 1)


if __name__ == "__main__":
    A = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    D, O, fr, i, n = A[0], A[1], A[2], int(A[3]), int(A[4]); os.makedirs(O, exist_ok=True); L = []
    for q in fr.split(","): a, *z = q.split("-"); L += range(int(a), int(z[0]) + 1 if z else int(a) + 1)
    for f in L[i::n]:
        im = (compose(f, D)[4:1084] * 255 + .5).astype(np.uint8); b = oi.ImageBuf(oi.ImageSpec(im.shape[1], im.shape[0], 3, oi.UINT8)); b.set_pixels(oi.ROI(), im); b.write(f"{O}/f_{f:04d}.png")
