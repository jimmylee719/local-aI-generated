"""後製：從 EXR（顏色、深度、遮罩）做出五種分層畫面、動態模糊、塵土、光暈、調色、掃描線轉場。用 Blender 內建 Python 跑。"""
import sys, os, json, math
import numpy as np, OpenImageIO as oi
HERE = os.path.dirname(os.path.abspath(__file__)); FPS = 24
def ss(a, b, x): t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


def load(p):
    s = oi.ImageInput.open(p); R = {}; k = 0
    while s.seek_subimage(k, 0): R[s.spec().get_string_attribute("name").split(".")[-1]] = s.read_image(k, 0, 0, s.spec().nchannels, oi.FLOAT); k += 1
    s.close(); return R["Combined"][..., :3], R["Depth"][..., 0], R["mask"][..., 0]


def gb(a, s):
    """可分離高斯（邊緣延伸）"""
    n = int(s * 2.6) + 1; k = np.exp(-.5 * (np.arange(-n, n + 1) / s) ** 2); k /= k.sum()
    for ax in (0, 1):
        p = [(0, 0)] * a.ndim; p[ax] = (n, n); q = np.pad(a, p, "edge"); c = np.zeros_like(a)
        for i, w in enumerate(k): c += w * np.take(q, np.arange(i, i + a.shape[ax]), ax)
        a = c
    return a


def down(a, k): h, w = a.shape[0] // k * k, a.shape[1] // k * k; return a[:h, :w].reshape(h // k, k, w // k, k, -1).mean((1, 3))


def up(a, H, W_):
    y = (np.arange(H) + .5) * a.shape[0] / H - .5; x = (np.arange(W_) + .5) * a.shape[1] / W_ - .5; y, x = np.clip(y, 0, a.shape[0] - 1.001), np.clip(x, 0, a.shape[1] - 1.001); i, j = y.astype(int), x.astype(int); u, v = (y - i)[:, None, None], (x - j)[None, :, None]
    return (a[i][:, j] * (1 - v) + a[i][:, j + 1] * v) * (1 - u) + (a[i + 1][:, j] * (1 - v) + a[i + 1][:, j + 1] * v) * u


def tone(x, e=1.):
    x = np.maximum(x, 0) * e; y = np.clip(x * (2.51 * x + .03) / (x * (2.43 * x + .59) + .14), 0, 1); return np.where(y < .0031308, y * 12.92, 1.055 * y ** (1 / 2.4) - .055)


def sat(c, s): l = (c @ np.array([.2126, .7152, .0722]))[..., None]; return l + (c - l) * s


def noise2(shape, n, seed):
    g = np.random.default_rng(seed).uniform(0, 1, (n * 9 // 16 + 2, n + 2, 1)); return up(g, *shape)[..., 0]


class Cam:
    def __init__(s, m, f, H, W_): s.M = np.array(m); s.I = np.linalg.inv(s.M); s.k = W_ / 2 / math.tan(math.radians(f) / 2); s.H, s.W = H, W_

    def proj(s, P):
        q = P @ s.I[:3, :3].T + s.I[:3, 3]; z = np.maximum(1e-3, -q[..., 2]); return q[..., 0] / z * s.k + s.W / 2, -q[..., 1] / z * s.k + s.H / 2, -q[..., 2]

    def world(s, z):
        x = (np.arange(s.W) + .5 - s.W / 2) / s.k; y = -(np.arange(s.H) + .5 - s.H / 2) / s.k; P = np.stack([x[None] * z, y[:, None] * z, -z], -1); return P @ s.M[:3, :3].T + s.M[:3, 3]


def raw(c): return tone(sat(c, 1.04) * np.array([1.0, .99, .95]), .56)


def clayview(c): l = c @ np.array([.3, .6, .1]); return np.repeat(tone(l, .50)[..., None], 3, -1)


def wireview(c): return tone(sat(c, 1.25) * np.array([.92, 1.0, 1.06]), .80)


def depthview(z, m):
    f = np.clip(1 - np.exp(-z / 130), 0, 1); f = np.where(z > 9e3, 1.02, f ** .62)[..., None]
    c = np.array([.004, .055, .050]) * (1 - f) + np.array([.0, .47, .40]) * f; k = ss(.15, .4, m)[..., None]; return c * (1 - k) + np.array([.80, 1., .16]) * k


BL = float(os.environ.get("BL", .42))          # 模糊量：1＝1.2 格（前後相機的間隔），.42 約 0.5 格＝180°，材質才看得見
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
    # 飛散碎屑（草屑、土粒）
    g = np.random.default_rng(11); C = np.array(o["m"][0])[:3, 3]; K = 90; B = g.uniform(-7, 7, (K, 3)) * (1, 1, .45); B = C + (B - C + 7e3) % 14 - 7; B[:, 2] = C[2] + (B[:, 2] - C[2]) * .4 - .6; A = c0.proj(B); E = c1.proj(B); sz = g.uniform(.004, .013, K); tint = g.uniform(0, 1, K); S = np.zeros((H, W_, 4))
    for i in range(K):
        if A[2][i] < 1.6 or E[2][i] < 1.6 or A[2][i] > 9: continue
        n = int(max(2, min(90, math.hypot(A[0][i] - E[0][i], A[1][i] - E[1][i])))); R = min(2.6, max(.7, sz[i] * cam.k / A[2][i])); col = np.array([.95, .88, .70]) if tint[i] > .6 else np.array([.34, .24, .09])
        al = min(1., 7 / n) * .55; t = np.linspace(0, 1, n); X_, Y_ = (A[0][i] + (E[0][i] - A[0][i]) * t), (A[1][i] + (E[1][i] - A[1][i]) * t); w = int(math.ceil(R))
        for dx in range(-w, w + 1):
            for dy in range(-w, w + 1):
                if dx * dx + dy * dy > R * R + .4: continue
                xi, yi = (X_ + dx).astype(int), (Y_ + dy).astype(int); k = (xi >= 0) & (xi < W_) & (yi >= 0) & (yi < H); k[k] &= z[yi[k], xi[k]] > A[2][i]; S[yi[k], xi[k]] = (*col, al)
    out = out * (1 - S[..., 3:]) + S[..., :3] * S[..., 3:]
    # 太陽光暈、鏡頭鬼影
    sx, sy, sz_ = cam.proj(C + np.array(o["sun"]) * 5000); vis = 0.
    if sz_ > 0 and -W_ * .2 < sx < W_ * 1.2 and -H * .4 < sy < H:
        i, j = int(np.clip(sy, 0, H - 1)), int(np.clip(sx, 0, W_ - 1)); vis = float((z[max(0, i - 12):i + 13, max(0, j - 12):j + 13] > 9e3).mean()); d = np.hypot(X - sx, Y - sy) / W_
        out += vis * (np.exp(-d / .10)[..., None] * np.array([1., .78, .56]) * .60 * (1 - .7 * fg[..., None]) + np.exp(-(d / .035) ** 2)[..., None] * 1.6 + .03 * np.exp(-((d - .26) / .012) ** 2)[..., None] * np.array([1., .55, .35]))
        for k, R, cc in () and ((1.45, .009, (1., .25, .20)), (1.62, .015, (.9, .5, .35)), (1.80, .007, (1., .3, .35)), (2.02, .019, (.45, .5, .30))):
            gx, gy = sx + (W_ / 2 - sx) * k, sy + (H / 2 - sy) * k; out += vis * .30 * ss(R, R * .55, np.hypot(X - gx, Y - gy) / W_)[..., None] * np.array(cc)
    b = down(np.maximum(0, out - .75), 8); out = out + up(gb(np.minimum(b, 4), 5) * .30 + gb(np.minimum(b, 4), 14) * .22, H, W_)
    # 調色：綠轉橄欖、土轉橘、暗部壓深帶暖
    M = np.array([[1.05, .05, -.01], [.01, .96, .01], [.00, .04, .90]]); out = np.maximum(0, out @ M.T); y = tone(sat(out, 1.07), .68); y = np.clip(y, 0, 1); y = y + .22 * (y - .42) * (1 - np.abs(2 * y - 1)); y = y * np.array([1.005, .995, .975]) + np.array([.008, .008, .010])
    vg = 1 - .20 * ss(.45, 1.1, np.hypot((X / W_ - .5) * 1.5, (Y / H - .5) * 1.5)); g = np.random.default_rng(fno + 9).normal(0, .006, (H, W_))
    return y * vg[..., None] + g[..., None]


# ---------------------------------------------------------------- 時間軸：(開始, 結束, 新畫面, 方向)；方向 1＝線往右、新畫面在左
WIPE = [(1.78, 2.26, "wire", 1), (2.95, 3.48, "clay", -1), (4.24, 4.78, "raw", 1), (5.44, 5.96, "depth", -1), (6.76, 7.28, "vfx", 1), (9.06, 9.46, "clay", -1), (10.12, 10.56, "raw", 1), (11.24, 11.66, "vfx", -1), (12.20, 12.64, "depth", 1), (13.28, 13.72, "vfx", -1), (15.34, 15.84, "raw", 1), (16.76, 17.22, "clay", -1), (18.00, 18.50, "depth", 1), (19.46, 19.96, "vfx", -1)]


def state(t):
    a = "vfx"
    if os.environ.get("ONLY"): return os.environ["ONLY"], None, 0, 0
    for t0, t1, n, d in WIPE:
        if t >= t1: a = n
        elif t > t0: return a, n, (t - t0) / (t1 - t0), d
        else: break
    return a, None, 0, 0


def need(f):
    """這一格要哪些算圖"""
    a, b, *_ = state(f / FPS); s = {"base"}; s |= {x for x in (a, b) if x in ("wire", "clay")}; return s


def compose(f, D):
    t = f / FPS; src = f; frz = 48 <= f <= 188
    if frz: src = 48
    a, b, k, d = state(t); c, z, m = load(f"{D}/base_{src:04d}.exr"); H, W_ = z.shape; o = json.load(open(f"{D}/m_{src:04d}.json"))

    def view(n):
        if n == "vfx": return vfx(c, z, m, o, o["f"], H, W_, f if not frz else 48)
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
