"""寫實版後製：AI 影格（放大到 1920×1088）＋3D 的深度與鏡頭 → 動態模糊、塵土。用 Blender 內建 Python 跑：postf.py 段落 第幾份 幾份"""
import sys, os, json, math; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import numpy as np, OpenImageIO as oi
from post import load, noise2, Cam, ss, up, gb
from segs import SEG
BL = float(os.environ.get("BL", .5))
def rd(p): return oi.ImageBuf(p).get_pixels(oi.FLOAT)[..., :3]
def lin(x): return np.where(x < .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4)
def srgb(x): x = np.clip(x, 0, 1); return np.where(x < .0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - .055)
def vfx(c, z, m, o, f, H, W_, fno):
    cam = Cam(o["m"][0], f, H, W_); c0, c1 = Cam(o["m"][1], f, H, W_), Cam(o["m"][2], f, H, W_); zc = np.minimum(z, 9e3)
    P = cam.world(zc); ax, ay, _ = c0.proj(P); bx, by, _ = c1.proj(P); vx, vy = ax - bx, ay - by; L = np.hypot(vx, vy); lim = W_ * .15; q = np.minimum(1, lim / (L + 1e-6)); vx, vy = vx * q * BL, vy * q * BL
    # 暖色空氣
    fog = (1 - np.exp(-zc / 1500))[..., None] * .22; el = np.clip((P[..., 2] - cam.M[2, 3]) / np.linalg.norm(P - cam.M[:3, 3], axis=-1), 0, 1)[..., None]; dnw = np.clip((cam.M[2, 3] - P[..., 2]) / np.linalg.norm(P - cam.M[:3, 3], axis=-1), 0, 1)[..., None]; fog = np.where(z[..., None] > 9e3, .62 - .52 * ss(.03, .42, el), fog); c = c * (1 - fog) + (np.array([1.32, 1.10, .88]) * (1 - ss(0, .16, el)) + np.array([1.04, 1.08, 1.12]) * ss(0, .16, el)) * (.82 - .62 * ss(.03, .30, dnw)) * fog
    fg = ss(.08, .42, m); bw = 1 - fg; Y, X = np.mgrid[0:H, 0:W_]; acc = np.zeros((H, W_, 3)); wt = np.full((H, W_), 1e-5); r = np.random.default_rng(fno).uniform(-.5, .5, (H, W_)); N = 27
    flat = np.concatenate([c * bw[..., None], bw[..., None]], -1).reshape(-1, 4)
    for i in range(N):
        t = (i + .5 + r * .9) / N - .5; j = np.clip((Y + vy * t + .5).astype(int), 0, H - 1) * W_ + np.clip((X + vx * t + .5).astype(int), 0, W_ - 1); s = flat[j]; acc += s[..., :3]; wt += s[..., 3]
    bg = acc / wt[..., None]; bg = np.where((wt < .02)[..., None], c, bg); out = bg * bw[..., None] + c * fg[..., None]
    # 塵土：面向鏡頭的軟團，有深度遮擋
    tex = noise2((256, 455), 28, 3); tex = .5 * tex + .5 * noise2((256, 455), 60, 4); D = np.zeros((H, W_))
    for x, y, w, rad, a, sd in o["puff"]:
        px, py, pz = cam.proj(np.array([x, y, w]))
        if pz < .5: continue
        R = rad * cam.k / pz
        if R < .6 or px < -R or px > W_ + R or py < -R or py > H + R: continue
        x0, x1, y0, y1 = int(max(0, px - R)), int(min(W_, px + R + 1)), int(max(0, py - R)), int(min(H, py + R + 1)); u, v = (np.arange(x0, x1) - px) / R, (np.arange(y0, y1)[:, None] - py) / R; g = np.maximum(0, 1 - u * u - v * v) ** 1.6
        n = tex[((v * 60 + sd * 7).astype(int)) % 256, ((u * 60 + sd * 13).astype(int)) % 455]; g = g * np.clip(.62 + (n - .5) * (2.2 if R < 40 else 1.0), 0, 1.2) * np.clip((z[y0:y1, x0:x1] - pz + .5) / .6, 0, 1); D[y0:y1, x0:x1] += g * a * .30
    D = (1 - np.exp(-D))[..., None]; out = out * (1 - D) + np.array([.62, .46, .33]) * .85 * D
    return out
if __name__ == "__main__":
    G, i, n = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]); D = f"{HERE}/out/exr"; O = f"{HERE}/film/post/{G}"; os.makedirs(O, exist_ok=True)
    for k, f in list(enumerate(SEG[G], 1))[i::n]:
        _, z, m = load(f"{D}/base_{f:04d}.exr"); o = json.load(open(f"{D}/m_{f:04d}.json")); H, W_ = z.shape
        c = rd(f"{HERE}/film/ai/{G}/a_{k:04d}.png"); v = up(rd(f"{HERE}/film/ctl/{G}v/v_{k:04d}.png"), H, W_)                 # v＝調過色的 3D 畫面
        if (G, f) == ("B", 198): c = v                                                                                   # 穿過騎士那一格 AI 畫不出來
        if G == "E":                                                                             # 空中的車手 AI 會把腳踏車畫散：前方車手改用 3D 的，邊緣柔化；落地後淡回 AI
            q = gb((m > .3) * (z > 2.5) * 1., 5); q = ss(.04, .45, q)[..., None] * (1 - ss(500, 510, float(f))); c = c * (1 - q) + v * np.array([.96, .80, .80]) * q
        r = np.arange(H, dtype=float); r[H - 160:] = H - 160 + (np.arange(160) * 116 / 160); c = c[r.round().astype(int)]             # 最下緣 44 列常冒出假字：上面的地面往下拉長蓋掉
        y = srgb(vfx(lin(c), z, m, o, o["f"], H, W_, f))
        im = (np.clip(y, 0, 1) * 255 + .5).astype(np.uint8); b = oi.ImageBuf(oi.ImageSpec(W_, H, 3, oi.UINT8)); b.set_pixels(oi.ROI(), im); b.write(f"{O}/b_{f:04d}.png")
