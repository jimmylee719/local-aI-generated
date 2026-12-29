"""小孩（和圓潤卡通人）的頭：整張臉是一個平滑距離場，從頭中心往外找表面，一層連續的皮，沒有融合腫塊（2026-12-29）。
座標同 craft_people：+Y 朝前、頭頂 z≈.2、單位約為真人 1.8 高的公尺。眼皮每格重算（blink），不用另外的眼瞼殼。
比例照小孩：下巴抬高縮小、鼻子短、眉骨削平、眼睛大、額頭圓、頰滿、下巴兩側收進去。"""
import math

import numpy as np

import _craft as C
import craft_giants as G
import craft_people as P

nss, obj, ball, flesh = G.nss, G.obj, G.ball, G.flesh
EYE, R = np.array([.0318, .0, .0985]), .0182                               # y 由表面反推
C0 = np.array([0, -.004, .052])


def ell(p, c, r):
    q = p - np.array(c)
    a, b = np.linalg.norm(q / r, axis=-1), np.linalg.norm(q / np.square(r), axis=-1)
    return a * (a - 1) / np.maximum(b, 1e-9)


def cap(p, a, b, r0, r1):
    a, b = np.array(a), np.array(b)
    ab = b - a
    u = np.clip((p - a) @ ab / (ab @ ab), 0, 1)
    return np.linalg.norm(p - a - u[..., None] * ab, axis=-1) - (r0 + (r1 - r0) * u)


def smin(a, b, k):
    h = np.clip(.5 + .5 * (b - a) / k, 0, 1)
    return b + (a - b) * h - k * h * (1 - h)


def field(p, ey=None):
    q = p.copy()
    q[..., 0] = np.sqrt(q[..., 0] ** 2 + 6e-6)                             # 左右對稱，中線不留折痕
    d = ell(q, (0, -.012, .120), (.0745, .0900, .0805))                    # 顱
    d = smin(d, ell(q, (0, .018, .076), (.0610, .0580, .0640)), .030)       # 臉
    d = smin(d, ell(q, (.0290, .0330, .0590), (.0300, .0320, .0300)), .034)  # 頰：低而滿
    d = smin(d, cap(q, (.0230, .0240, .0470), (.0030, .0440, .0310), .0230, .0180), .034)    # 下顎：從頰一路包到下巴，不留凹
    d = smin(d, ell(q, (0, .0560, .0215), (.0130, .0125, .0110)), .022)     # 下巴（小）
    d = smin(d, ell(q, (0, .0560, .0430), (.0260, .0200, .0190)), .026)     # 嘴的底
    d = smin(d, cap(q, (0, .0670, .1010), (0, .0775, .0750), .0060, .0070), .018)    # 鼻樑（低、短）
    d = smin(d, ell(q, (0, .0830, .0715), (.0080, .0080, .0070)), .0085)     # 鼻頭
    d = smin(d, ell(q, (.0082, .0775, .0692), (.0046, .0058, .0046)), .0065)  # 鼻翼
    d = -smin(-d, ell(q, (.0320, .0835, .0995), (.0200, .0110, .0140)), .018)  # 眼窩：很淺
    if ey is not None:
        d = smin(d, np.linalg.norm(q - np.array([EYE[0], ey, EYE[2]]), axis=-1) - (R + .0016), .011)   # 眼皮包著眼球
    return d


def solve(D, ey=None):
    """方向 D（…×3 單位向量）→ 表面點。"""
    lo, hi = np.full(D.shape[:-1], .02), np.full(D.shape[:-1], .19)
    for _ in range(22):
        m = (lo + hi) / 2
        o = field(C0 + D * m[..., None], ey) > 0
        lo, hi = np.where(o, lo, m), np.where(o, m, hi)
    return C0 + D * ((lo + hi) / 2)[..., None]


def toward(P_):
    d = np.asarray(P_, float) - C0
    return d / np.linalg.norm(d, axis=-1, keepdims=True)


def eye_mat(iris):
    k = G.Nodes("h_eye")
    s = k.N.new("ShaderNodeSeparateXYZ")
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    k.L.new(oc, s.inputs[0])
    x, y, z = s.outputs
    r = k.math("MULTIPLY", k.math("SQRT", k.math("ADD", k.math("MULTIPLY", x, x), k.math("MULTIPLY", z, z))), 1 / R)
    r = k.math("ADD", r, k.rng(y, -.001, .001, 9, 0))
    an = k.math("ARCTAN2", z, x)
    n = k.N.new("ShaderNodeTexNoise")
    n.noise_dimensions = "1D"
    n.inputs["Scale"].default_value, n.inputs["Detail"].default_value = 9., 3.
    k.L.new(an, n.inputs["W"])
    c = k.mix(k.rng(n.outputs["Fac"], .35, .65), tuple(q * .55 for q in iris), tuple(min(1, q * 1.5) for q in iris))
    c = k.mix(k.rng(z, -.009, .008), k.mix(.45, c, tuple(min(1, q * 2.2) for q in iris)), k.mix(.45, c, tuple(q * .3 for q in iris)))      # 上暗下亮：眼皮的影子
    c = k.mix(k.rng(r, .50, .585), c, tuple(q * .16 for q in iris))         # 虹膜外圈
    c = k.mix(k.rng(r, .255, .285, 1, 0), c, (.003, .003, .004))
    w = k.mix(k.rng(z, .004, .015), (.78, .75, .71), (.46, .42, .41))
    k.put(k.b.inputs["Base Color"], k.mix(k.rng(r, .585, .625), c, w))
    k.b.inputs["Roughness"].default_value = .12
    k.b.inputs["Coat Weight"].default_value = .6
    return k.m


class ChildHead:
    def __init__(self, skin, parent, iris=(.10, .20, .12), brow=1.):
        nu, nv = 700, 400                                                  # 經度（臉前面加密）、緯度
        u = np.arange(nu) / nu * 2 - 1
        az = np.pi * (.42 * u + .58 * np.sign(u) * np.abs(u) ** 2.4)
        el = np.linspace(-np.pi / 2 + .01, np.pi / 2 - .01, nv)
        A, E = np.meshgrid(az, el, indexing="ij")
        D = np.stack([np.sin(A) * np.cos(E), np.cos(A) * np.cos(E), np.sin(E)], -1)
        s0 = solve(toward(EYE + [0, .07, 0]))                              # 眼睛那裡的臉有多前面
        self.ey = ey = float(s0[1]) - R * .82
        V = solve(D, ey)
        N = np.cross(np.roll(V, -1, 0) - np.roll(V, 1, 0), np.gradient(V, axis=1))
        N /= np.linalg.norm(N, axis=-1, keepdims=True) + 1e-12
        N *= np.sign((N * D).sum(-1, keepdims=True))
        x, y, z = np.abs(V[..., 0]), V[..., 1], V[..., 2]
        fr = nss(y, .040, .058)
        w = .0205
        q = np.clip(x / w, 0, 1.3)
        zc = .0410 + .0046 * q ** 2 - .0010 * np.exp(-(x / .0035) ** 2)       # 嘴縫：嘴角往上
        t = np.sqrt(np.clip(1 - q ** 2, 0, 1))
        cup = 1 - .30 * np.exp(-(x / .0030) ** 2)
        up = np.exp(-((z - zc - .0036) / (.0031 * cup)) ** 2) * t
        lo = np.exp(-((z - zc + .0046) / .0038) ** 2) * np.sqrt(np.clip(1 - (x / (w * .84)) ** 2, 0, 1))
        g = lambda cx, cz, rx, rz: np.exp(-((x - cx) / rx) ** 2 - ((z - cz) / rz) ** 2)
        h = .0022 * up + .0031 * lo - .0030 * np.exp(-((z - zc) / .0011) ** 2) * nss(q, 1.12, .92) - .0014 * g(w + .0012, .0462, .0030, .0032)
        h += -.0010 * np.exp(-(x / .0030) ** 2) * nss(z, .047, .051) * nss(z, .063, .058) - .0013 * g(0, .0300, .012, .0036)      # 人中、唇下的溝
        h += -.0030 * g(.0052, .0655, .0026, .0018)                          # 鼻孔
        V = V + N * (h * fr)[..., None]
        # 眼皮：閉著的位置＝包著眼球的皮；張開的位置＝縮到眼球後面。每格用眼縫的形狀決定哪些點張開
        self.V = V.reshape(-1, 3)
        c = np.array([EYE[0], ey, EYE[2]])
        xs, Q = np.abs(self.V[:, 0]), self.V.copy()
        Q[:, 0] = xs
        self.X = (xs - EYE[0]) / .0184
        self.near = np.flatnonzero((np.abs(self.X) < 1.5) & (np.abs(self.V[:, 2] - EYE[2]) < .022) & (self.V[:, 1] > .035))
        v = Q[self.near] - c
        self.open = c + v / np.linalg.norm(v, axis=1, keepdims=True) * R * .78
        self.open[:, 0] *= np.sign(self.V[self.near, 0])
        self.N = N.reshape(-1, 3)[self.near]
        self.Xn, self.zn = self.X[self.near], self.V[self.near, 2]
        a = np.arange(nu)
        F = [(i, j) for i in a for j in range(nv - 1)]
        i, j = np.array(F).T
        k = (i + 1) % nu
        self.o = P.give(obj("child_face", self.V, np.stack([i * nv + j, i * nv + j + 1, k * nv + j + 1, k * nv + j], 1).tolist()), skin, parent)
        bz = EYE[2] + .0245 + .0036 * np.sin(np.clip((x - .012) / .040, 0, 1) * np.pi) - .0020 * np.clip((x - .036) / .018, 0, 1)
        self.brow = (np.exp(-((z - bz) / (.0029 - .0014 * np.clip((x - .016) / .036, 0, 1))) ** 4) * nss(x, .012, .019) * nss(x, .053, .042) * nss(y, .03, .045) * .62 * brow).ravel()
        for nm, val in (("lip", np.clip(np.maximum(up, lo) * 1.15, 0, 1) * fr * .62), ("blush", (.52 * g(.043, .062, .019, .016) + .30 * g(0, .0715, .013, .010)) * fr), ("beard", 0 * x), ("brow", self.brow)):
            P.attr(self.o, nm, val)
        P.attr(self.o, "rest", self.V, "FLOAT_VECTOR")
        # 眼球：一顆球、花紋寫在材質裡；亮點掛在頭上，不跟著轉
        m = eye_mat(iris)
        gl = G.flat("h_glint", (1, 1, 1), .2)
        b = next(n for n in gl.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        b.inputs["Emission Color"].default_value, b.inputs["Emission Strength"].default_value = (.95, .97, 1, 1), 1.5
        self.eyes, self.gl = [], []
        for s in (-1, 1):
            e = P.empty("eye", parent, (s * EYE[0], ey, EYE[2]))
            P.give(ball((0, 0, 0), (R,) * 3, 48), m, e)
            self.eyes.append(e)
            for dx, dz, r in ((.0042, .0050, .0021), (-.0040, -.0046, .0010)):
                self.gl.append(P.give(ball((s * EYE[0] + dx, ey + math.sqrt(R * R - dx * dx - dz * dz), EYE[2] + dz), (r, .0006, r), 14), gl, parent))
        self.lash = []
        L = G.flat("h_lash", (.045, .026, .016), .6)
        self.lx = np.linspace(-1.0, 1.06, 40)
        for s in (-1, 1):
            n, mm = 40, 6
            self.lash.append((s, P.give(obj("lash", np.zeros((n * mm, 3)), [(i * mm + j, i * mm + (j + 1) % mm, (i + 1) * mm + (j + 1) % mm, (i + 1) * mm + j) for i in range(n - 1) for j in range(mm)]), L, parent)))
        self.last = None
        self.blink(0.)

    def slit(self, X, b):
        q = np.clip(1 - X * X, 0, 1)
        lo = EYE[2] - .0092 * q ** .78 + .0014 * X
        return lo, lo + (.0204 * q ** .64) * (1 - b) + .0002

    def blink(self, b):
        """b：0 張開、1 閉上。"""
        b = min(1., max(0., b))
        if self.last is not None and abs(self.last - b) < 1e-3:
            return
        self.last = b
        lo, up = self.slit(self.Xn, b)
        m = nss(self.zn, lo - .0002, lo + .0005) * nss(self.zn, up + .0002, up - .0005) * nss(np.abs(self.Xn), 1., .95) * float(b < .97)
        c = self.V[self.near] + self.N * (.0004 * np.exp(-((self.zn - up - .0008) / .0011) ** 2) - .0008 * np.exp(-((self.zn - up - .0040 * (1 - b)) / .0013) ** 2) * (1 - b) + .0002 * np.exp(-((self.zn - lo + .0008) / .0010) ** 2))[:, None] * (np.abs(self.Xn) < 1.05)[:, None]
        V = self.V.copy()
        V[self.near] = c * (1 - m[:, None]) + self.open * m[:, None]
        P.setv(self.o, V)
        for s, o in self.lash:                                             # 上睫毛：一條貼著上眼皮邊、外眼角翹起的線
            X = self.lx
            _, up = self.slit(np.clip(X, -1, 1), b)
            x, dz = X * .0184, up + .0004 - EYE[2]
            q = np.stack([EYE[0] + x, self.ey + np.sqrt(np.maximum((R + .002) ** 2 - x ** 2 - dz ** 2, 1e-6)), EYE[2] + dz + .0020 * np.clip((X - .80) / .26, 0, 1) ** 1.5], -1)
            d = toward(q)
            q = (solve(d, self.ey) + d * .0010) * np.array([s, 1, 1])      # 貼在真的皮上，不會一截一截陷進去
            w = .00115 * np.clip((X + 1.02) / .5, .12, 1) * np.clip((1.10 - X) / .16, .1, 1) * (.75 + .45 * np.clip(X, 0, 1))
            a = np.arange(6) / 6 * 2 * np.pi
            P.setv(o, (q[:, None] + np.stack([0 * a, np.cos(a) * 1.6, np.sin(a)], -1)[None] * w[:, None, None]).reshape(-1, 3))

    def on(self, D, lift=0.):
        """方向 → 皮上的點（頭髮貼著長用）。"""
        D = np.asarray(D, float)
        D = D / np.linalg.norm(D, axis=-1, keepdims=True)
        p = solve(D)
        return p + D * np.asarray(lift)[..., None] if np.ndim(lift) else p + D * lift


def strand(o, seg, i, r):
    """記下每束頭髮的（繞一圈的角度, 沿長度, 深淺），髮絲紋路才會順著髮束走，不是木紋。"""
    n = len(o.data.vertices)
    a = np.arange(n) % seg * 2 * np.pi / seg
    P.attr(o, "hair", np.stack([np.cos(a) + 7.3 * i, np.sin(a), np.arange(n) // seg * .035], 1), "FLOAT_VECTOR")
    P.attr(o, "tone", np.full(n, r))
    return o


def hair_mat(name, col, fine=5.):
    k = G.Nodes(name)
    p = k.attr("hair", "Vector")
    f, g_ = k.noise(p, fine, 4, .7), k.noise(p, fine * .32, 2)
    t = k.math("ADD", k.math("MULTIPLY", f, .75), k.math("MULTIPLY", k.attr("tone"), .30))
    c = k.mix(k.rng(t, .32, .80), tuple(x * .45 for x in col), tuple(min(1, x * 1.45) for x in col))
    k.put(k.b.inputs["Base Color"], k.mix(k.rng(g_, .45, .7, 0, .35), c, tuple(x * .55 for x in col)))
    k.put(k.b.inputs["Roughness"], k.rng(f, .3, .7, .34, .52))
    k.put(k.b.inputs["Normal"], k.bump(f, .55, .0012))
    return k.m


def parted_hair(H, mat, parent, n=430, seed=7):
    """中分、往兩側垂到耳後的髮束，貼著頭長；髮際線是柔和的倒 V。"""
    r = np.random.default_rng(seed)
    pt = lambda a, e: np.array([math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)])
    L = []
    for s in (-1, 1):
        for i in range(n):
            f = i / (n - 1)
            e0 = math.radians(60 + 34 * f + r.normal(0, .25))
            a0 = s * math.radians(1.2)
            a1, e1 = s * math.radians(88 + 34 * f), math.radians(12 + 16 * f)
            j, lay = r.normal(0, .016), .0012 + .0048 * r.random() + .0030 * math.sin(math.pi * min(1, f * 3))
            u = np.linspace(0, 1, 13)
            D = []
            for q in u:
                p = pt(a0, e0) * (1 - q) + pt(a1, e1) * q
                D.append(p / np.linalg.norm(p) + np.array([0, .16, .10]) * (1 - f) ** 2 * math.sin(math.pi * q) * .55 * (1 if f < 1 else 0) + j * math.sin(math.pi * q) * np.array([0, .3, 1]))
            Q = H.on(np.array(D), lay * np.sin(np.pi * np.clip(u * .92 + .08, 0, 1)) ** .5 + .0004)
            w = .00145 * r.uniform(.5, 1.45) * np.clip(np.sin(np.pi * (.12 + .80 * u)), .15, 1)
            L.append(strand(flesh([tuple(v) for v in Q], list(w), list(w * .8), 6, 3), 6, len(L), r.random()))
    return P.give(P.join(L, "hair"), mat, parent)
