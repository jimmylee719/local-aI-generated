"""晨湖：樹、蘆葦、木樁、遠山、水波。全部用程式算，不下載模型或貼圖。"""
import math, sys, os
import numpy as np
import bpy
sys.path.insert(0, os.path.expanduser("~/ai-studio/tools/3d/scenes"))
from _craft import vnoise, tubev

TAU = math.tau


def unit(v): return v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-12)


def mesh(name, V, F, mats, mi=None, attrs=None, smooth=True):
    """F：(n,4) 或 (n,3) 陣列，可給清單（混合）。attrs：{名稱: 每點數值}"""
    F = F if isinstance(F, list) else [F]
    m = bpy.data.meshes.new(name)
    m.vertices.add(len(V)); m.vertices.foreach_set("co", np.asarray(V, np.float32).ravel())
    idx = np.concatenate([f.ravel() for f in F]).astype(np.int32)
    cnt = np.concatenate([np.full(len(f), f.shape[1]) for f in F]).astype(np.int32)
    m.loops.add(len(idx)); m.loops.foreach_set("vertex_index", idx)
    m.polygons.add(len(cnt)); m.polygons.foreach_set("loop_start", np.concatenate([[0], np.cumsum(cnt)[:-1]]).astype(np.int32))
    m.update(calc_edges=True)
    m.polygons.foreach_set("use_smooth", np.full(len(cnt), smooth))
    for x in (mats if isinstance(mats, (list, tuple)) else [mats]): m.materials.append(x)
    if mi is not None: m.polygons.foreach_set("material_index", np.asarray(mi, np.int32))
    for k, v in (attrs or {}).items():
        a = m.attributes.new(k, "FLOAT", "POINT"); a.data.foreach_set("value", np.asarray(v, np.float32))
    m.update()
    o = bpy.data.objects.new(name, m); bpy.context.scene.collection.objects.link(o)
    return o


def tubeF(n, seg, o=0):
    i, k = np.meshgrid(np.arange(n - 1), np.arange(seg), indexing="ij"); i, k = i.ravel(), k.ravel(); k1 = (k + 1) % seg
    return o + np.stack([i * seg + k, i * seg + k1, (i + 1) * seg + k1, (i + 1) * seg + k], -1)


# ------------------------------------------------------------------ 樹：老柳樹，泡在水裡
def tree(name, seed, bark, leaf, H=6.5, lean=.25, stems=2, leafk=1., spread=1., reach=None):
    r = np.random.default_rng(seed)
    V, F, A, n = [], [], [], 0
    tips = []
    SEG = [14, 10, 7, 5, 4, 3]

    def branch(p, d, L, R, lv):
        nonlocal n
        k = [12, 11, 9, 7, 6, 5][lv]
        P = [p]; D = d.copy(); dirs = [d]
        wob = [.13, .24, .27, .26, .24, .2][lv]
        for i in range(k):
            D = D + r.normal(0, wob, 3)
            u = i / k
            D[2] += [.05, .07, .05, .0, -.08, -.16][lv] + (.04 if lv < 3 else 0)      # 細枝下垂
            D = unit(D); P.append(P[-1] + D * L / k); dirs.append(D)
        P = np.array(P); t = np.linspace(0, 1, len(P))
        rad = R * (1 - t * [.45, .62, .7, .75, .8, .8][lv])
        if lv == 0: rad = rad * (1 + .85 * np.exp(-t * 11))       # 根部外張
        sg = SEG[lv]
        T = tubev(P, rad, sg)
        if lv < 3:                                                  # 樹幹的稜和瘤
            a = np.linspace(0, TAU, sg, endpoint=False)
            q = 1 + (.20 if lv == 0 else .12) * np.sin(a[None] * 3 + t[:, None] * 5 + seed) + .34 * (vnoise(T, 2.6 / max(R, .06) * .1, 3, seed=seed) - .5) * 1.6
            T = P[:, None] + (T - P[:, None]) * q[..., None]
        V.append(T.reshape(-1, 3)); F.append(tubeF(len(P), sg, n)); n += len(P) * sg
        A.append(np.full(len(P) * sg, R))
        if lv >= 4:
            for i in range(1, len(P)): tips.append((P[i], dirs[i], rad[i]))
        if lv == 5: return
        nc = [6, 6, 5, 5, 4][lv]
        lo = [.50, .34, .25, .2, .15][lv]
        ph = r.uniform(0, TAU)
        for c in range(nc):
            u = lo + (1 - lo) * (c + r.uniform(.2, .9)) / nc if c < nc - 1 else 1.
            f = u * (len(P) - 1); i = min(int(f), len(P) - 2)
            q = P[i] + (P[i + 1] - P[i]) * (f - i); dd = dirs[min(i + 1, len(dirs) - 1)]
            s = unit(np.cross(dd, [.3, .2, 1.])); b = np.cross(dd, s); ph += 2.4 + r.normal(0, .35)
            ang = math.radians(r.uniform(32, 66)) if c < nc - 1 else math.radians(r.uniform(5, 22))
            nd = unit(dd * math.cos(ang) + (s * math.cos(ph) + b * math.sin(ph)) * math.sin(ang) * [1., spread, 1, 1, 1][lv])
            if lv < 2 and nd[2] < .02: nd[2] = abs(nd[2]) * .5 + .05
            branch(q, unit(nd), L * r.uniform(*[(.62, .88), (.55, .8), (.5, .74), (.46, .7), (.45, .7)][lv]) * (1.12 - .35 * u), R * (.62 if c < nc - 1 else .55) * (1 - .4 * u) + .0012, lv + 1)

    for s in range(stems):
        a = r.uniform(0, TAU) if s else 0.
        d = unit(np.array([lean * math.cos(a) * (1 + .7 * s) if s else lean, lean * math.sin(a) * (1 + .7 * s), 1.]))
        branch(np.array([.16 * s * math.cos(a), .16 * s * math.sin(a), -.7]), d, H * .50 * (1 - .15 * s), H * .034 * (1 - .28 * s), 0)
    if reach is not None: pass
    # 葉：長橢圓、沿中肋對折、下垂
    tp = np.array([x[0] for x in tips]); td = np.array([x[1] for x in tips])
    keep = vnoise(tp, .95, 3, seed=seed + 9) + r.normal(0, .035, len(tp)) > .47; tp, td = tp[keep], td[keep]        # 葉團之間留洞
    per = max(1, int(round(4 * leafk)))
    c = np.repeat(np.arange(len(tp)), per); m = len(c)
    ln = r.uniform(.06, .115, m); w = ln * r.uniform(.14, .21, m)
    d = unit(td[c] * .55 + r.normal(0, .62, (m, 3)) + np.array([0, 0, -.35]))
    p = tp[c] + r.normal(0, .035, (m, 3))
    s = unit(np.cross(d, unit(r.normal(0, 1, (m, 3))))); up = np.cross(s, d)
    pr = np.array([[0, 0, 0], [.35, 1, .22], [.35, 0, 0], [.35, -1, .22], [.72, .8, .16], [.72, 0, -.05], [.72, -.8, .16], [1.05, 0, -.2]])
    LV = p[:, None] + d[:, None] * (pr[:, 0] * ln[:, None])[..., None] + s[:, None] * (pr[:, 1] * w[:, None])[..., None] + up[:, None] * (pr[:, 2] * w[:, None])[..., None]
    o = n + np.arange(m)[:, None] * 8
    LQ = np.concatenate([o + np.array([[1, 4, 5, 2]]), o + np.array([[2, 5, 6, 3]])])
    LT = np.concatenate([o + np.array([[0, 1, 2]]), o + np.array([[0, 2, 3]]), o + np.array([[4, 7, 5]]), o + np.array([[5, 7, 6]])])
    BF = np.concatenate(F)
    VV = np.concatenate(V + [LV.reshape(-1, 3)])
    ob = mesh(name, VV, [BF, LQ, LT], [bark, leaf], np.r_[np.zeros(len(BF)), np.ones(len(LQ) + len(LT))],
              {"rnd": np.r_[np.concatenate(A), np.repeat(r.random(m), 8)], "mid": np.r_[np.zeros(n), np.tile([0, 1, 0, 1, 1, 0, 1, 0], m)]})
    print("樹", name, "枝面", len(BF), "葉", m, flush=True)
    return ob


def inst(o, loc, rz=0., s=1., tilt=(0, 0)):
    q = bpy.data.objects.new(o.name + "_i", o.data); bpy.context.scene.collection.objects.link(q)
    q.location = loc; q.rotation_euler = (tilt[0], tilt[1], rz); q.scale = (s,) * 3
    return q


def reeds(name, seed, mat, n=150, R=.7, H=1.7):
    r = np.random.default_rng(seed); k = 9
    a = r.uniform(0, TAU, n); q = R * np.sqrt(r.random(n)); b = np.stack([q * np.cos(a), q * np.sin(a) * .8, np.full(n, -.4)], -1)
    h = H * r.uniform(.55, 1.1, n) + .4; bend = r.uniform(.05, .55, n) ** 1.3; da = a + r.normal(0, .9, n)
    t = np.linspace(0, 1, k)[None]; w = r.uniform(.006, .012, n)[:, None] * (1 - t ** 2.2) * 1.0 + .0006
    x = bend[:, None] * h[:, None] * t ** 2.4
    c = np.stack([b[:, :1] + np.cos(da)[:, None] * x, b[:, 1:2] + np.sin(da)[:, None] * x, b[:, 2:] + h[:, None] * (t - .32 * bend[:, None] * t ** 3)], -1)
    fa = r.uniform(0, TAU, n); s = np.stack([np.cos(fa), np.sin(fa), 0 * fa], -1)[:, None]
    V = np.stack([c - s * w[..., None], c + s * w[..., None]], 2).reshape(-1, 3)
    o = (np.arange(n)[:, None] * k + np.arange(k - 1)[None]).ravel()[:, None] * 2
    return mesh(name, V, o + np.array([[0, 1, 3, 2]]), mat, attrs={"rnd": np.repeat(r.random(n), 2 * k), "hgt": np.tile(np.repeat(t[0], 2), n)})


def stake(name, seed, mat, H=1.7, R=.06):
    r = np.random.default_rng(seed); z = np.linspace(-1., H, 44)
    P = np.stack([.05 * np.sin(z * 1.3 + seed) * z / 2, .04 * np.cos(z * 1.1 + seed) * z / 2, z], -1)
    T = tubev(P, R * (1 - .18 * (z + 1) / (H + 1)), 26)
    a = np.linspace(0, TAU, 26, endpoint=False)
    n = vnoise(np.stack([np.cos(a)[None] * 1.2 + 0 * z[:, None], np.sin(a)[None] * 1.2 + 0 * z[:, None], z[:, None] * .35 + 0 * a[None]], -1), 2.6, 4, seed=seed)
    T = P[:, None] + (T - P[:, None]) * (1 + .75 * (n - .5))[..., None]
    T[-1, :, 2] += .10 * np.sin(a * 2 + seed) + .05 * (n[-1] - .5); T[-2, :, 2] += .05 * np.sin(a * 2 + seed)
    top = T[-1].mean(0) - [0, 0, .015]
    V = np.r_[T.reshape(-1, 3), top[None]]; b = 43 * 26; k = np.arange(26)
    return mesh(name, V, [tubeF(44, 26), np.stack([b + k, b + (k + 1) % 26, np.full(26, len(V) - 1)], -1)], mat, attrs={"rnd": np.full(len(V), r.random())})


# ------------------------------------------------------------------ 遠山：一層一層
def ridge(name, seed, mat, y, W, h, depth, nx=700, ny=70, base=0., rough=1.):
    x = np.linspace(-W, W, nx); v = np.linspace(0, 1, ny); X, Q = np.meshgrid(x, v)
    big = vnoise(np.stack([x / W * 3.2 + seed, 0 * x + seed, 0 * x], -1), 1., 5, .52, seed)
    prof = h * (.30 + 1.35 * np.clip(big - .22, 0, 1) ** 1.15)
    prof = prof * (1 - .62 * np.exp(-((x / y + .10) / .13) ** 2))            # 太陽那邊留一個山谷
    rid = 1 - np.abs(2 * vnoise(np.stack([X / W * 10, Q * 2.2, 0 * X + seed], -1), 1., 5, .55, seed + 3) - 1)
    Z = prof[None] * np.sin(np.clip(Q, 0, 1) * math.pi / 2) ** .9 * (.80 + .25 * rid) + base
    det = vnoise(np.stack([X, Q * depth, 0 * X], -1), 1 / (h * .035 + 1.2), 3, .6, seed)      # 樹冠的顆粒
    Z += rough * (det - .5) * (h * .035 + 1.0) * np.clip(Q * 8, 0, 1)
    Z[0] = -2
    V = np.stack([X, y + Q * depth + 14 * (rid - .5) * Q, Z], -1).reshape(-1, 3)
    i, k = np.meshgrid(np.arange(ny - 1), np.arange(nx - 1), indexing="ij"); o = (i * nx + k).ravel()[:, None]
    return mesh(name, V, o + np.array([[0, 1, nx + 1, nx]]), mat, attrs={"rnd": det.ravel()})


# ------------------------------------------------------------------ 水波：線性水波方程（重力＋表面張力），頻譜法，每一步都是精確解
class Lake:
    def __init__(s, x0=-22., y0=-6., nx=768, ny=1408, d=.0573, fps=30):
        s.nx, s.ny, s.d, s.x0, s.y0 = nx, ny, d, x0, y0
        kx = np.fft.rfftfreq(nx, d) * TAU; ky = np.fft.fftfreq(ny, d) * TAU
        s.KX, s.KY = np.meshgrid(kx, ky); K = np.hypot(s.KX, s.KY)
        s.w = np.sqrt(9.81 * K + 7.4e-5 * K ** 3); s.dt = 1 / fps
        s.c, s.s = np.cos(s.w * s.dt), np.sin(s.w * s.dt)
        damp = np.exp(-(.09 + .00025 * K ** 2) * s.dt)
        s.K = K; s.damp = damp.astype(np.float32)
        s.a = np.zeros(K.shape, complex); s.b = np.zeros(K.shape, complex); s.f = 0
        s.x = x0 + np.arange(nx) * d; s.y = y0 + np.arange(ny) * d
        s.rng = np.random.default_rng(5)
        ex = np.clip(np.minimum(np.arange(nx), nx - np.arange(nx)) / 60, 0, 1); ey = np.clip(np.minimum(np.arange(ny), ny - np.arange(ny)) / 60, 0, 1)
        s.edge = (np.outer(ey, ex) ** .15).astype(np.float32)

    def step(s, drone, vel):
        """drone＝(x,y,離水高度)。下洗氣流：中央壓下、外圈推出，加上紊流的小擾動。"""
        x, y, h = drone
        sg = .085 + .014 * h; amp = 4.6 * math.exp(-max(h - .5, 0) / 1.15)
        i0, i1 = np.searchsorted(s.x, [x - 2.6, x + 2.6]); j0, j1 = np.searchsorted(s.y, [y - 2.6, y + 2.6])
        P = np.zeros((s.ny, s.nx), np.float32)
        if amp > .01 and i1 > i0 and j1 > j0:
            X, Y = np.meshgrid(s.x[i0:i1] - x, s.y[j0:j1] - y); q = np.hypot(X, Y)
            ph = TAU * 2.35 * s.f * s.dt
            g = -np.exp(-(q / sg) ** 2) * (.12 + 1.5 * math.sin(ph) + .55 * math.sin(ph * .72 + 1)) 
            tur = s.rng.normal(0, 1, (X.shape[0] // 3 + 1, X.shape[1] // 3 + 1)).repeat(3, 0).repeat(3, 1)[:X.shape[0], :X.shape[1]]
            for _ in range(3): tur = (tur + np.roll(tur, 1, 0) + np.roll(tur, -1, 0)) / 3; tur = (tur + np.roll(tur, 1, 1) + np.roll(tur, -1, 1)) / 3
            tur *= 2.4
            P[j0:j1, i0:i1] = amp * (g + .34 * tur * np.exp(-(q / (2.6 * sg)) ** 2)) * s.dt * .16
        F = np.fft.rfft2(P)
        a = s.a * s.c + s.b * s.s; b = -s.a * s.s + s.b * s.c        # a＝高度, b＝速度/ω
        s.a, s.b = a * s.damp, (b + F * np.sqrt(s.K) * .32) * s.damp; s.f += 1

    def height(s):
        g = np.fft.irfft2(s.a, (s.ny, s.nx)).astype(np.float32) * s.edge
        return g

    def sample(s, g, X, Y):
        u = np.clip((X - s.x0) / s.d, 0, s.nx - 1.01); v = np.clip((Y - s.y0) / s.d, 0, s.ny - 1.01)
        inn = (X > s.x0) & (X < s.x[-1]) & (Y > s.y0) & (Y < s.y[-1])
        i, j = u.astype(int), v.astype(int); p, q = u - i, v - j
        return ((g[j, i] * (1 - p) + g[j, i + 1] * p) * (1 - q) + (g[j + 1, i] * (1 - p) + g[j + 1, i + 1] * p) * q) * inn


from concurrent.futures import ThreadPoolExecutor
POOL = ThreadPoolExecutor(6)
_w = np.random.default_rng(11)
_n = 46
_lam = np.exp(_w.uniform(math.log(.16), math.log(4.5), _n)); _k = TAU / _lam
_th = _w.normal(1.25, .55, _n)                                           # 風從左前方輕輕吹
WIND = np.stack([_k * np.cos(_th), _k * np.sin(_th), np.sqrt(9.81 * _k + 7.4e-5 * _k ** 3), _w.uniform(0, TAU, _n), .00125 * _lam ** .92 * _w.uniform(.5, 1.3, _n)], -1)


def wind(X, Y, t, cell, amp=1.):
    """小風浪：46 個正弦波，波長小於網格兩倍的自動淡掉（遠處才不會閃爍）。"""
    Z = np.zeros(X.shape, np.float32)
    gust = (.35 + 1.3 * vnoise(np.stack([X * .055 + t * .05, Y * .028 - t * .03, 0 * X], -1), 1., 2, seed=4)).astype(np.float32)
    x32, y32, ce = X.astype(np.float32), Y.astype(np.float32), np.asarray(cell, np.float32)
    def one(q):
        kx, ky, w, p, a = (np.float32(v) for v in q); lam = TAU / math.hypot(kx, ky)
        return a * np.clip(np.float32(lam) / ce / 2.5 - 1, 0, 1) * np.sin(kx * x32 + ky * y32 + np.float32((p - w * t) % TAU))
    for r in POOL.map(one, WIND): Z += r
    return Z * gust * amp


class Water:
    """跟著鏡頭的水面網格：螢幕上每格差不多大，近處細、遠處粗。"""
    def __init__(s, mat, nu=620, nv=900):
        s.nu, s.nv = nu, nv
        i, k = np.meshgrid(np.arange(nv - 1), np.arange(nu - 1), indexing="ij"); o = (i * nu + k).ravel()[:, None]
        s.o = mesh("water", np.zeros((nu * nv, 3)), o + np.array([[0, 1, nu + 1, nu]]), mat)

    def update(s, cam, yaw, lake, g, t, amp, hfov=.80, back=False):
        h = max(cam[2], .12)
        e = np.linspace(0, 1, s.nv) ** 1.0
        a0, a1 = math.radians(68), math.radians(.045)                    # 俯角：近→遠
        ang = a1 + (a0 - a1) * (1 - e) ** 1.35
        R = h / np.tan(ang); th = np.linspace(-hfov, hfov, s.nu)
        RR, TH = np.meshgrid(R, th, indexing="ij")
        X = cam[0] + RR * np.sin(TH - yaw); Y = cam[1] + RR * np.cos(TH - yaw)
        cr = np.gradient(R)[:, None]; cell = np.maximum(np.abs(cr), RR * (th[1] - th[0]))
        Z = wind(X, Y, t, cell, amp) if amp > 0 else np.zeros(X.shape, np.float32)
        if g is not None: Z = Z + lake.sample(g, X, Y) * np.clip(1.7 - cell / .12, 0, 1)
        s.o.data.vertices.foreach_set("co", np.stack([X, Y, Z], -1).astype(np.float32).ravel()); s.o.data.update()


def leaves_float(name, mat, n=700, seed=8, box=(-6, 6, -1, 42)):
    r = np.random.default_rng(seed)
    # 一群一群漂，不要平均撒
    c = np.stack([r.uniform(box[0], box[1], 60), r.uniform(box[2], box[3], 60)], -1)
    p = c[r.integers(0, 60, n)] + r.normal(0, .55, (n, 2)); a = r.uniform(0, TAU, n); L = r.uniform(.035, .065, n); W = L * r.uniform(.18, .3, n)
    pr = np.array([[-1, 0, .1], [-.3, 1, .06], [-.3, 0, 0], [-.3, -1, .06], [.4, .8, .06], [.4, 0, 0], [.4, -.8, .06], [1, 0, .22]])
    d = np.stack([np.cos(a), np.sin(a)], -1); s = np.stack([-np.sin(a), np.cos(a)], -1)
    XY = p[:, None] + d[:, None] * (pr[:, 0] * L[:, None])[..., None] + s[:, None] * (pr[:, 1] * W[:, None])[..., None]
    Z = pr[None, :, 2] * L[:, None] + .004
    o = np.arange(n)[:, None] * 8
    Q = np.concatenate([o + np.array([[1, 4, 5, 2]]), o + np.array([[2, 5, 6, 3]])]); T = np.concatenate([o + np.array([[0, 1, 2]]), o + np.array([[0, 2, 3]]), o + np.array([[4, 7, 5]]), o + np.array([[5, 7, 6]])])
    ob = mesh(name, np.concatenate([XY, Z[..., None]], -1).reshape(-1, 3), [Q, T], mat, attrs={"rnd": np.repeat(r.random(n), 8), "mid": np.tile([0, 1, 0, 1, 1, 0, 1, 0], n)})

    def upd(lake, g, t, amp):
        z = wind(p[:, 0], p[:, 1], t, np.full(n, .05), amp)
        if g is not None: z = z + lake.sample(g, p[:, 0], p[:, 1])
        ob.data.vertices.foreach_set("co", np.concatenate([XY, (Z + z[:, None])[..., None]], -1).astype(np.float32).ravel()); ob.data.update()
    return ob, upd


class Birds:
    """一小群水鳥，兩節翅膀，每隻拍翅的節奏不同。"""
    def __init__(s, mat, n=9, seed=3):
        s.n = n; r = np.random.default_rng(seed); s.ph = r.uniform(0, TAU, n); s.fr = r.uniform(2.3, 2.9, n)
        k = np.arange(n) - n // 2; s.off = np.stack([k * 1.5 + r.normal(0, .35, n), -np.abs(k) * 1.1 + r.normal(0, .4, n), r.normal(0, .35, n)], -1)
        F = []
        for b in range(n):
            o = b * 16
            F += [[o, o + 1, o + 2, o + 3]] + [[o + 4, o + 5, o + 6, o + 7], [o + 5, o + 8, o + 9, o + 6], [o + 10, o + 11, o + 12, o + 13], [o + 11, o + 14, o + 15, o + 12]]
        s.o = mesh("birds", np.zeros((n * 16, 3)), np.array(F), mat, smooth=False)

    def update(s, c, d, t):
        d = unit(np.array(d, float)); sd = unit(np.cross(d, [0, 0, 1.])); up = np.cross(sd, d); V = []
        for b in range(s.n):
            p = np.array(c) + sd * s.off[b, 0] + d * s.off[b, 1] + up * (s.off[b, 2] + .12 * math.sin(t * s.fr[b] * TAU + s.ph[b]))
            a = math.sin(t * s.fr[b] * TAU + s.ph[b]); a1 = .15 + .62 * a; a2 = a1 - .35 + .5 * math.sin(t * s.fr[b] * TAU + s.ph[b] - 1.)
            V += [p + d * .42, p + up * .055, p - d * .36, p - up * .055]
            for q in (1, -1):
                j = p + sd * q * .36 * math.cos(a1) + up * .36 * math.sin(a1); e = j + sd * q * .46 * math.cos(a2) + up * .46 * math.sin(a2)
                V += [p + d * .12, j + d * .15, j - d * .09, p - d * .12, e - d * .04, e - d * .12]
        s.o.data.vertices.foreach_set("co", np.array(V, np.float32).ravel()); s.o.data.update()
