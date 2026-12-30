"""第三輪：乾淨的細線輪廓（人車詳細、草地只留大輪廓）＋顏色對齊參考圖的 3D 底圖"""
import sys, os; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import numpy as np, post as P, OpenImageIO as oi
from segs import SEG, REF
G, i, n = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]); D = HERE + "/out/exr"; FR = SEG[G]
rd = lambda p: oi.ImageBuf(p).get_pixels(oi.FLOAT)[..., :3]
def save(k, f, a):
    a = np.repeat(a[..., None], 3, -1) if a.ndim == 2 else a; a = (np.clip(a, 0, 1) * 255 + .5).astype(np.uint8); os.makedirs(f"{HERE}/film/ctl/{G}{k}", exist_ok=True)
    b = oi.ImageBuf(oi.ImageSpec(a.shape[1], a.shape[0], 3, oi.UINT8)); b.set_pixels(oi.ROI(), a.copy()); b.write(f"{HERE}/film/ctl/{G}{k}/{k}_{f:04d}.png")
def edge(a, s, t):                       # 高斯 → 梯度 → 非極大值抑制，線寬約 1–2 像素
    a = P.gb(a, s); y, x = np.gradient(a); g = np.hypot(x, y); h = np.abs(x) > np.abs(y); s1 = np.sign(x * y)
    q = lambda dy, dx: np.roll(g, (dy, dx), (0, 1)); dg = np.minimum(np.abs(x), np.abs(y)) > .41 * np.maximum(np.abs(x), np.abs(y))
    A = np.where(dg, np.where(s1 > 0, q(1, 1), q(1, -1)), np.where(h, q(0, 1), q(1, 0))); B = np.where(dg, np.where(s1 > 0, q(-1, -1), q(-1, 1)), np.where(h, q(0, -1), q(-1, 0)))
    return (g > t) & (g >= A) & (g >= B)
c, z, m = P.load(f"{D}/base_{REF[G]:04d}.exr"); s0 = P.down(P.raw(c), 4); r0 = P.down(rd(f"{HERE}/film/ref_{G}.png"), 4)
ms, ss_, mr, sr = s0.mean((0, 1)), s0.std((0, 1)), r0.mean((0, 1)), r0.std((0, 1))
for no, f in list(enumerate(FR, 1))[i::n]:
    c, z, m = P.load(f"{D}/base_{f:04d}.exr"); w = P.raw(c); save("v", no, P.down((w - ms) * (sr / ss_) ** .7 + mr, 2)); w = P.down(w, 2); l = w @ np.array([.3, .6, .1]); zz = P.down(z[..., None], 2)[..., 0]; mm = P.gb(P.down(m[..., None], 2)[..., 0], 3) > .06
    lz = np.log(np.clip(zz, .5, 9e3)); rg = w[..., 0] - w[..., 1]                                   # 紅減綠：小徑和草地的分界
    e = (edge(l, 1.1, .035) & mm) | edge(lz, 3.2, .05) & ~mm | (edge(rg, 5., .0045) & ~mm & (zz < 400)) | (edge(l, 2.2, .024) & ~mm & (zz < 60)); k = e.copy()
    for a, b in ((0, 1), (1, 0)): k |= np.roll(e, (a, b), (0, 1))
    k[:4] = k[-4:] = False; k[:, :4] = k[:, -4:] = False      # 邊界雜線會讓 AI 在畫面下緣畫出假字
    save("e", no, k.astype(float))
