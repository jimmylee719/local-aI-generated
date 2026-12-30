"""一條巧克力折斷（長片「能量」第 4 位，ONE CHOCOLATE BAR，44 公克、235 大卡）。單位公分，桌面 z=0，鏡頭在 −Y。
    import craft_chocolate as K; a = K.Chocolate(parent=None); a.update(t)      # a.snap＝折斷的秒數
試片：blender -b --factory-startup -noaudio -P craft_chocolate.py -- Chocolate 輸出資料夾 [check|still|motion] [寬]
折斷是慢動作（時間放慢約 6 倍）：先繃緊彎一點 → 沿溝旁邊不規則裂開 → 兩半彈開再慢慢轉 → 碎屑照拋物線落桌、會停在桌上。
兩個斷面是同一張曲面的正反面，合起來剛好吻合。不畫品牌，標籤只寫熱量。"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _craft as C  # noqa: E402
import craft_giants as G  # noqa: E402
import craft_people as P  # noqa: E402
import craft_sea as S  # noqa: E402
import craft_space as SP  # noqa: E402
import craft_subs as U  # noqa: E402
import craft_titan as T_  # noqa: E402
import craft_trebuchet as W  # noqa: E402

TAU, V3, unit = C.TAU, Vector, C._unit
PX, PY, NX, NY = 1.9, 2.0, 7, 3                              # 一格的大小、格數（13.3 × 6 公分）
LX, LY, BASE, TOP = PX * NX / 2, PY * NY / 2, .21, .34
SLOW = 6.                                                    # 慢動作倍數
GV = 981 / SLOW ** 2


def height(x, y):
    """巧克力正面的高度：一格一格鼓起、圓角斜邊、中間浮雕一顆可可果。"""
    u, v = ((x + LX) / PX) % 1 * 2 - 1, ((y + LY) / PY) % 1 * 2 - 1
    q = (np.abs(u) ** 7 + np.abs(v) ** 7) ** (1 / 7)
    h = BASE + TOP * S.smooth(q, .955, .70)
    h -= .020 * np.exp(-((q - .60) / .030) ** 2)                                                   # 一圈細框線
    a = .55
    p, w = u * PX / 2 * math.cos(a) + v * PY / 2 * math.sin(a), -u * PX / 2 * math.sin(a) + v * PY / 2 * math.cos(a)
    e = np.sqrt((p / .47) ** 2 + (w / (.255 * (1 - .30 * p))) ** 2)
    rib = .5 + .5 * np.cos(w / (.255 * np.sqrt(np.clip(1 - (p / .50) ** 2, .05, 1))) * 8.2)
    h += S.smooth(e, 1.04, .84) * (.030 + .026 * rib * S.smooth(e, 1., .7))
    ed = np.minimum(LX - np.abs(x), LY - np.abs(y))                                                # 外緣收圓
    return h * (.35 + .65 * np.sqrt(np.clip(ed / .10, 0, 1))) + .012 * (C.vnoise(np.stack([x, y, 0 * x], -1), .9, 2) - .5)


def crack(y):
    """斷線：大致沿著一條溝，中間偏進格子裡。"""
    z = np.zeros_like(y)
    return -.10 + 1.9 * (C.vnoise(np.stack([y * .42, z + 3.3, z], -1), 1, 3, .5, 2) - .48) + .22 * (C.vnoise(np.stack([y * 2.6, z, z], -1), 1, 3, .6, 5) - .5)


def rough(y, z):
    """斷面的起伏：貝殼狀的大面＋顆粒。"""
    q = np.stack([y, z, 0 * y], -1)
    return .34 * (C.vnoise(q, 1.5, 3, .55, 8) - .5) + .15 * (C.vnoise(q, 7., 3, .6, 9) - .5) - .05 * S.smooth(C.vnoise(q, 11, 2, .5, 3), .66, .80)


def choc_mat():
    k = G.Nodes("ck_choc")
    r = k.attr("rest", "Vector")
    br = k.attr("br")
    a, b, c_ = k.noise(r, .8, 5, .6), k.noise(r, 9, 6, .65), k.noise(r, 42, 4, .7)
    c = k.mix(k.rng(a, .3, .7), (.098, .037, .0185), (.066, .0245, .0125))
    c = k.mix(k.rng(b, .56, .74, 0, .30), c, (.150, .066, .036))
    inner = k.mix(k.rng(c_, .32, .68), (.165, .078, .042), (.072, .029, .015))
    k.put(k.b.inputs["Base Color"], k.mix(br, c, inner))
    ro = k.rng(b, .3, .7, .27, .43)
    k.put(k.b.inputs["Roughness"], k.math("ADD", ro, k.math("MULTIPLY", br, .36)))
    k.put(k.b.inputs["Coat Weight"], k.math("MULTIPLY", k.math("SUBTRACT", 1., br), .28))
    k.b.inputs["Coat Roughness"].default_value = .16
    lw = k.N.new("ShaderNodeLayerWeight")                                                           # 邊緣一點點透光感（EEVEE 不開次表面）
    lw.inputs["Blend"].default_value = .3
    k.b.inputs["Emission Color"].default_value = (.22, .065, .026, 1)
    k.put(k.b.inputs["Emission Strength"], k.math("MULTIPLY", lw.outputs["Facing"], .055))
    n = k.bump(b, .10, .02)
    n = k.bump(k.math("MULTIPLY", c_, br), .8, .05, n)
    k.put(k.b.inputs["Normal"], k.bump(k.noise(r, 90, 3), .05, .006, n))
    return k.m


def bar(side, mat, parent):
    """半條：side −1 左、1 右。上面、下面、外圍一圈和斷面是同一張皮。"""
    n, m = (190 if side < 0 else 250), 200
    y = np.linspace(-LY, LY, m)
    s = np.linspace(0, 1, n)
    s = s + .0
    xb = crack(y)
    X = side * LX + (xb[None] - side * LX) * s[:, None]
    Y = np.broadcast_to(y, X.shape)
    top, bot = np.stack([X, Y, height(X, Y)], -1), np.stack([X, Y, 0 * X + .012 * np.sin(X * 3) * np.sin(Y * 2.2)], -1)
    nr = np.abs(X - xb[None])                                                                      # 斷口上緣崩掉的小缺角
    ch = C.vnoise(np.stack([X, Y, 0 * X], -1), 5.5, 3, .6, 13)
    whole = top[..., 2].copy()                                                                      # 還沒斷的時候是完整的
    top[..., 2] -= np.minimum(top[..., 2] * .6, .34 * S.smooth(ch, .50, .62) * np.exp(-(nr / .085) ** 2))
    eb = np.clip(np.exp(-(nr / .075) ** 2) * (.5 + 1.6 * ch), 0, 1).ravel()
    dr = np.clip(np.minimum(LX - np.abs(X), LY - np.abs(Y)) / .16, 0, 1)
    top[..., 0] *= 1 - .006 * (1 - dr)
    V = [top.reshape(-1, 3), bot.reshape(-1, 3)]
    f = lambda i, j, o=0: o + i * m + j
    F = [(f(i, j), f(i + 1, j), f(i + 1, j + 1), f(i, j + 1)) for i in range(n - 1) for j in range(m - 1)]
    o = n * m
    F += [(f(i, j, o), f(i, j + 1, o), f(i + 1, j + 1, o), f(i + 1, j, o)) for i in range(n - 1) for j in range(m - 1)]
    F += [(f(i, 0), f(i, 0, o), f(i + 1, 0, o), f(i + 1, 0)) for i in range(n - 1)] + [(f(i, m - 1), f(i + 1, m - 1), f(i + 1, m - 1, o), f(i, m - 1, o)) for i in range(n - 1)]
    F += [(f(0, j), f(0, j + 1), f(0, j + 1, o), f(0, j, o)) for j in range(m - 1)]
    k = 26                                                                                          # 斷面：從上緣到下緣
    zt = top[-1, :, 2]
    w = np.linspace(0, 1, k)
    Z = zt[None] * (1 - w[:, None]) + bot[-1, :, 2][None] * w[:, None]
    Yb = np.broadcast_to(y, Z.shape)
    Xb = xb[None] + rough(Yb, Z) * np.minimum(1, np.minimum(w, 1 - w)[:, None] * 26)
    o2 = 2 * o
    V.append(np.stack([Xb, Yb, Z], -1).reshape(-1, 3))
    F += [(f(i, j, o2), f(i + 1, j, o2), f(i + 1, j + 1, o2), f(i, j + 1, o2)) for i in range(k - 1) for j in range(m - 1)]
    V = np.concatenate(V)
    if side > 0:
        F = [tuple(reversed(q)) for q in F]
    o_ = S.mesh("bar", V, F, mat, parent)
    P.attr(o_, "br", np.concatenate([eb, 0 * eb, np.ones(k * m)]))
    V0 = V.copy()
    V0[:o, 2] = whole.ravel()
    return o_, V0, V, np.concatenate([0 * eb, 0 * eb, np.ones(k * m)]), np.concatenate([eb, 0 * eb, np.ones(k * m)])


def section(a, w, h, e=5.):
    c, s = np.cos(a), np.sin(a)
    r = (np.abs(c) ** e + np.abs(s) ** e) ** (-1 / e)
    return c * r * w, s * r * h


class Chocolate:
    speed, near, clip = 0, .5, 400
    snap = .9
    t0, dt, tstill = .35, .24, 1.75

    def __init__(self, parent=None):
        self.root = r = P.empty("choc", parent, (0, 0, 8.2))
        self.L, self.R = P.empty("left", r), P.empty("right", r)
        m = choc_mat()
        self.bars, self.broken = [bar(-1, m, self.L), bar(1, m, self.R)], None
        self._wrap(self.R)
        self._crumbs(parent, m)

    def _wrap(self, e):
        """錫箔（揉過、撕開翻起的邊）＋外面一圈紙套。"""
        n, m = 210, 420
        a = np.linspace(0, TAU, m, endpoint=False)
        r = np.random.default_rng(3)
        z = np.zeros(m)
        ring = np.stack([np.cos(a) * 2.2, np.sin(a) * 2.2, z], -1)
        x0 = 1.75 + 1.3 * (C.vnoise(ring, .9, 2, .5, 4) - .5) + .55 * (C.vnoise(ring, 4., 3, .6, 6) - .5)      # 撕開的邊
        s = np.linspace(0, 1, n) ** 1.15
        X = x0[None] + (LX + .75 - x0[None]) * s[:, None]
        A = np.broadcast_to(a, X.shape)
        end = S.smooth(X, LX - .05, LX + .60)
        y, z = section(A, LY + .07, .40, 6.)
        z = z * (1 - .90 * end) + .315 + .02
        z = z + .035 * np.sin(y * 15) * S.smooth(X, LX + .22, LX + .45)                               # 壓摺的封口
        out = X - x0[None]                                                                           # 離撕邊多遠
        petal = (.35 + 1.0 * C.vnoise(ring, 1.4, 2, .5, 9))[None]
        curl = np.clip(1 - out / 1.25, 0, 1) ** 1.8 * petal
        nn = np.stack([0 * A, np.sign(np.cos(A)) * np.abs(np.cos(A)) ** 3, np.sin(A)], -1)
        nn = unit(nn)
        Q = np.stack([X, y, z], -1) + nn * (curl * .95)[..., None] + np.array([1., 0, 0]) * (curl * .50)[..., None]
        per = 2 * (LY * 2 + .8)
        uv = np.stack([X, A / TAU * per], -1).reshape(-1, 2)
        h = SP.crumple(uv, 1.25, 5, .60) + SP.crumple(uv, .62, 8, .30)
        seam = np.minimum(1, np.minimum(A, TAU - A) * 4)
        cov = S.smooth(X, 3.2, 3.5) * S.smooth(X, 6.55, 6.25)                                          # 紙套壓著的地方平一點
        Q += nn * (np.maximum(h.reshape(X.shape), -.045) * seam * (1 - .75 * cov) * (1 + 1.2 * curl))[..., None]
        fm = SP.foil_mat("ck_foil", (.80, .78, .75), (.90, .88, .86), .24, .7, 1., .0)
        o = S.mesh("foil", Q.reshape(-1, 3), C.quads(n, m, 0, False), fm, e)
        md = o.modifiers.new("th", "SOLIDIFY")
        md.thickness, md.offset = .012, 1
        self.foil = (o, Q.reshape(-1, 3), (nn * (np.minimum(curl, 1.) * (1 - cov))[..., None]).reshape(-1, 3), (A * 3 + X * 2.2).ravel())
        # 紙套
        n, m = 90, 360
        a = np.linspace(0, TAU, m, endpoint=False)
        X = np.broadcast_to(np.linspace(3.35, 6.40, n)[:, None], (n, m))
        A = np.broadcast_to(a, X.shape)
        w = .012 * np.sin(X * 2.1 + A * 3) + .018 * (C.vnoise(np.stack([X * .8, np.cos(A) * 2, np.sin(A) * 2], -1), 1, 3) - .5)
        y, z = section(A, LY + .165 + w, .485 + w, 7.)
        k = G.Nodes("ck_paper")
        rs = k.attr("rest", "Vector")
        gold = k.attr("gold")
        fb = k.noise(rs, 26, 5, .7, (.4, 1, 1))
        k.put(k.b.inputs["Base Color"], k.mix(gold, k.mix(k.rng(fb, .3, .7), (.085, .006, .009), (.120, .010, .013)), (.80, .52, .20)))
        k.put(k.b.inputs["Metallic"], gold)
        k.put(k.b.inputs["Roughness"], k.math("SUBTRACT", .60, k.math("MULTIPLY", gold, .30)))
        k.b.inputs["Specular IOR Level"].default_value = .18
        k.put(k.b.inputs["Normal"], k.bump(fb, .10, .01))
        o = S.mesh("sleeve", np.stack([X, y, z + .335], -1).reshape(-1, 3), C.quads(n, m, 0, False), k.m, e)
        gx = X.ravel()
        P.attr(o, "gold", np.maximum(np.exp(-((gx - 3.56) / .040) ** 6), np.maximum(np.exp(-((gx - 6.20) / .040) ** 6), np.exp(-((gx - 3.69) / .014) ** 6))))
        md = o.modifiers.new("th", "SOLIDIFY")
        md.thickness, md.offset = .022, 1
        gm = C.paint("ck_gold", (.86, .58, .24),   .34, .55, grime=.1, micro=.02)
        zt = .335 + .485 + .062
        for body, size, y in (("235", 1.36, .55), ("KCAL", .56, -.55), ("44 g milk chocolate", .215, -1.35)):
            U.text(body, size, gm, e, (4.94, y, zt), (0, 0, 0), .004)

    def _crumbs(self, e, m):
        r = np.random.default_rng(11)
        n = 340
        self.cr = r.lognormal(-2.95, .62, n).clip(.012, .22)
        D, F = None, []
        u, v = np.meshgrid(np.linspace(0, math.pi, 7)[1:-1], np.linspace(0, TAU, 9, endpoint=False), indexing="ij")
        D = np.stack([np.sin(u) * np.cos(v), np.sin(u) * np.sin(v), np.cos(u)], -1).reshape(-1, 3)
        q = len(D)
        B = np.empty((n, q, 3))
        for i in range(n):
            f = np.ones(q)
            for _ in range(8):
                f = np.minimum(f, r.uniform(.45, .95) / np.maximum(D @ unit(r.normal(size=3)), .05))
            B[i] = D * f[:, None] * self.cr[i] * r.uniform(.6, 1.3, 3)
            F += C.quads(5, 9, i * q)
        self.B = B
        y = r.uniform(-LY, LY, n)
        z = r.uniform(.03, .55, n)
        self.p0 = np.stack([crack(y), y, z], -1)
        # 速度（公分／片子秒）：主要沿面的法線噴出來，小的比較快
        sp = 5.5 * (.05 / self.cr) ** .30 * r.uniform(.4, 1.3, n)
        self.v0 = np.stack([r.normal(0, .55, n) * sp, r.normal(0, .35, n) * sp, (r.uniform(.15, 1.1, n)) * sp], -1)
        self.ax, self.w = unit(r.normal(size=(n, 3))), r.uniform(1.5, 9, n)
        self.dl = r.uniform(0, .05, n) + (r.random(n) < .25) * r.uniform(.1, 1.2, n)                 # 有些晚一點才掉
        o = self.crumbs = S.mesh("crumbs", B.reshape(-1, 3), F, m, e)
        for p in o.data.polygons:
            p.use_smooth = False
        P.attr(o, "br", np.ones(n * q))

    def pose(self, t):
        """(兩半打開的角度, 分開的距離, 繃緊)"""
        u = t - self.snap
        if u < 0:                                                                                     # 慢慢彎到 3 度、停住繃緊
            pre = G.ss(t, self.snap - .80, self.snap - .18)
            return .105 * pre, 0., pre
        ring = math.exp(-u * 2.6) * math.sin(u * 10.5)
        a = .105 * math.exp(-u * 9) + .34 * (1 - math.exp(-u * 6.5)) + .15 * ring + .10 * u
        return a, 1.55 * (1 - math.exp(-u * 4.6)) + .24 * ring + .20 * u, math.exp(-u * 7)

    def world(self, t):
        w = P_rot(self, t)
        return w

    def update(self, t):
        a, d, pre = self.pose(t)
        if self.broken != (t >= self.snap):                                                          # 折斷那一格才換成崩過的邊
            self.broken = t >= self.snap
            for o, v0, v1, b0, b1 in self.bars:
                P.setv(o, v1 if self.broken else v0)
                P.attr(o, "br", b1 if self.broken else b0)
        k = pre if t < self.snap else 0
        j = .008 * k * math.sin(t * 71)
        R = Matrix.Rotation(math.radians(57) + .05 * math.sin(.8 * t), 4, "X") @ Matrix.Rotation(math.radians(-9) + .06 * math.sin(.55 * t + .6), 4, "Z") @ Matrix.Rotation(.05 * math.sin(.7 * t), 4, "Y")
        self.root.matrix_local = Matrix.Translation((.3, 0, 8.2 + .12 * math.sin(1.1 * t))) @ R
        for e, s in ((self.L, -1), (self.R, 1)):                                                    # 繞斷線的背面轉開
            c = Matrix.Translation((-.05, 0, 0))
            e.matrix_local = Matrix.Translation((s * d * (.62 if s < 0 else .38) + j, 0, 0)) @ c @ Matrix.Rotation(-s * a * (1.15 if s < 0 else .7), 4, "Y") @ Matrix.Rotation(s * a * .16, 4, "Z") @ Matrix.Rotation(-s * max(0, a - .105) * .55, 4, "X") @ c.inverted()
        o, Q, nn, ph = self.foil                                                                     # 錫箔翻起的邊被震得抖一陣
        u = t - self.snap
        P.setv(o, Q + nn * ((.30 * math.exp(-max(0, u) * 1.9) * G.ss(u, 0, .05) if u > 0 else 0) * np.sin(max(0, u) * 25 - ph) + .015 * np.sin(1.7 * t + ph))[:, None])
        u = np.maximum(0, t - self.snap - self.dl)
        Rn = np.array(self.root.matrix_local)
        p0 = self.p0 @ Rn[:3, :3].T + Rn[:3, 3]
        v = self.v0 @ Rn[:3, :3].T
        rest = self.cr * .55
        tl = (v[:, 2] + np.sqrt(v[:, 2] ** 2 + 2 * GV * np.maximum(.01, p0[:, 2] - rest))) / GV       # 落到桌面的時間
        uu = np.minimum(u, tl)
        p = p0 + v * uu[:, None]
        p[:, 2] -= GV * uu ** 2 / 2
        after = np.maximum(0, u - tl)                                                                  # 落地彈一小下、滾一點就停
        b = .75 * np.exp(-after * 2.4) * np.abs(np.sin(np.minimum(after * 4.2, math.pi * 3))) * (after > 0) * np.minimum(1, self.cr * 14)
        p[:, 2] += b
        p[:, :2] += v[:, :2] * (.34 * (1 - np.exp(-after * 2)))[:, None]
        ang = self.w * (uu + .45 * (1 - np.exp(-after * 2)))
        c, s = np.cos(ang)[:, None, None], np.sin(ang)[:, None, None]
        k_ = self.ax[:, None]
        B = self.B * c + np.cross(np.broadcast_to(k_, self.B.shape), self.B) * s + k_ * np.sum(k_ * self.B, -1, keepdims=True) * (1 - c)
        B = B * np.where(u > 0, 1., .001)[:, None, None]
        P.setv(self.crumbs, (B + p[:, None]).reshape(-1, 3))

    def check(self):
        J = []
        for hz in (240, 480):
            Z = np.array([self.pose(i / hz)[:2] for i in range(int(self.snap * hz) + 3, int(3 * hz))])
            J.append(np.abs(np.diff(Z, 2, axis=0)).max() * hz * hz)
        X, Y = np.meshgrid(np.linspace(-LX, LX, 900), np.linspace(-LY, LY, 400), indexing="ij")
        v = height(X, Y).mean() * 4 * LX * LY
        print(f"TRIS check 折點倍數 {J[1] / J[0]:.2f}、體積 {v:.1f} cm3、約 {v * 1.27:.0f} g（目標 44 g）")
        print("TRIS 三角形", sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in bpy.data.objects if o.type == "MESH"))


def P_rot(a, t):
    return a.root.matrix_local


def bokeh(w=1536, h=864, seed=5):
    """失焦的廚房：暖色燈泡的圓光斑、深色櫃子。"""
    r = np.random.default_rng(seed)
    x, y = np.meshgrid(np.linspace(-1.78, 1.78, w), np.linspace(-1, 1, h))
    I = np.zeros((h, w, 3))
    I += np.array([.050, .034, .026]) * (1.0 + .5 * y)[..., None]
    I += np.array([.30, .145, .055]) * (np.exp(-(((x - 1.05) / .75) ** 2 + ((y - .35) / .55) ** 2)) * .75)[..., None]
    I += np.array([.055, .085, .125]) * (np.exp(-(((x + 1.25) / .60) ** 2 + ((y - .2) / .8) ** 2)))[..., None]
    for _ in range(46):
        cx, cy, q, b = r.uniform(-1.8, 1.8), r.uniform(-.35, 1.), r.uniform(.045, .13), r.uniform(.05, .42)
        d = np.hypot(x - cx, y - cy) / q
        c = np.array([1., .62, .27]) if r.random() < .8 else np.array([.55, .75, 1.])
        I += c * (b * (1 / (1 + np.exp((d - 1) * 34))) * (.72 + .40 * np.clip(d, 0, 1) ** 5))[..., None]
    im = bpy.data.images.new("bokeh", w, h, float_buffer=True)
    im.pixels.foreach_set(np.concatenate([I, np.ones((h, w, 1))], -1).astype("f").ravel())
    im.pack()
    return im


def scene():
    sc = bpy.context.scene
    w = bpy.data.worlds.new("w")
    sc.world = w
    w.use_nodes = True
    next(n for n in w.node_tree.nodes if n.type == "BACKGROUND").inputs["Color"].default_value = (.085, .072, .064, 1)
    im = bokeh()
    m = bpy.data.materials.new("bokeh")
    m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links
    N.clear()
    e, t, o = N.new("ShaderNodeEmission"), N.new("ShaderNodeTexImage"), N.new("ShaderNodeOutputMaterial")
    t.image = im
    L.new(t.outputs["Color"], e.inputs["Color"])
    L.new(e.outputs[0], o.inputs["Surface"])
    bpy.ops.mesh.primitive_plane_add(size=1)
    bd = bpy.context.object
    bd.data.materials.append(m)
    bd.visible_shadow = False
    S.area((-15, -13, 24), (0, 0, 8), 11, 9000, (1., .86, .70), "DISK")                          # 主光：左上大軟燈
    S.area((21, -4, 15), (0, 0, 8), 5, 5200, (1., .66, .38), "DISK")                              # 右側暖光，勾出斜邊
    S.area((-7, 17, 21), (0, 0, 8), 7, 7600, (.72, .84, 1.), "DISK")                              # 後上冷輪廓光
    S.area((-1, -1, 34), (0, 1, 0), 2.5, 7000, (1., .88, .74), "DISK")                            # 頂光：把影子打在桌上
    S.area((4, -24, 5), (0, 0, 8), 16, 1500, (1., .82, .66), "DISK")
    # 桌面：舊橡木板
    tb = W.Timber(5)
    for i in range(7):
        y = -24 + i * 11.2
        tb.beam((-62, y, -1.6), (62, y, -1.6), 11.0, 3.2, cracks=3, step=1.4, round_=.05, tone=[.2, .8, .45, .1, .6, .3, .9][i])
    ob = tb.make("table", W.oak("ck_table", (.105, .048, .022), (.040, .024, .015), (.014, .008, .005), .42), None)
    for q in ob.data.materials[0].node_tree.nodes:                                                   # 室內桌面沒有曬白
        if q.type == "MIX" and any(x.type == "RGBA" and abs(x.default_value[0] - .35) < 1e-3 and abs(x.default_value[1] - .325) < 1e-3 for x in q.inputs):
            next(x for x in q.inputs if x.type == "RGBA" and abs(x.default_value[0] - .35) < 1e-3).default_value = (.055, .034, .022, 1)
    for nm in ("rest", "ring"):
        A = np.empty(len(ob.data.vertices) * 3)
        ob.data.attributes[nm].data.foreach_get("vector", A)
        ob.data.attributes[nm].data.foreach_set("vector", (A * .055).astype("f"))
    # 桌上：可可豆、掰下來的幾格、可可粉
    r = np.random.default_rng(8)
    bm = W.rock_mat("ck_bean", (.17, .075, .038), (.070, .028, .014), 1.6)
    V, F, R = [], [], []
    u, v = np.meshgrid(np.linspace(0, math.pi, 26)[1:-1], np.linspace(0, TAU, 32, endpoint=False), indexing="ij")
    D = np.stack([np.cos(u), np.sin(u) * np.cos(v), np.sin(u) * np.sin(v)], -1).reshape(-1, 3)
    k, put = 0, []
    for i in range(42):
        a = r.uniform(0, TAU)
        c = np.array([[-10.5, 5.5], [11.5, 7.5], [14, -2.5]][i % 3]) + r.normal(0, 2.1, 2)
        for _ in range(200):
            if all(np.hypot(*(c - p)) > 1.45 for p in put):
                break
            c = np.array([[-10.5, 5.5], [11.5, 7.5], [14, -2.5]][i % 3]) + r.normal(0, 2.6, 2)
        put.append(c)
        q = D * (1 + .20 * (C.vnoise(D * 1.7 + i * 5, 1, 3) - .5) + .05 * np.sin(np.arctan2(D[:, 2], D[:, 1]) * 2))[:, None]
        q = q * np.array([.92, .47, .29]) * r.uniform(.85, 1.1)
        M = np.array(Matrix.Rotation(a, 3, "Z") @ Matrix.Rotation(r.normal(0, .25), 3, "X"))
        V.append(q @ M.T + [c[0], c[1], .29])
        F += C.quads(24, 32, k)
        R.append(q + i * 2.7)
        k += len(q)
    ob = S.mesh("beans", np.concatenate(V), F, bm)
    P.attr(ob, "rest", np.concatenate(R), "FLOAT_VECTOR")
    a = KEEP["a"]

    def hits(t):
        u = t - a.snap
        if u <= 0:
            return []
        M = a.root.matrix_local
        return [(u * 1.4, tuple(M @ V3((-.05, y, .3))), .22) for y in (-2.2, 0., 2.2)]
    dust = T_.Dust(hits, n=44, ev=3, col=(.30, .155, .080), reach=1.5, life=2.6, seed=3, size=1.35, tall=.4)
    gl = bpy.data.lights.new("gap", "POINT")                                                          # 裂開的瞬間，縫裡透出一點暖光
    gl.color, gl.shadow_soft_size = (1., .46, .14), .5
    go = bpy.data.objects.new("gap", gl)
    sc.collection.objects.link(go)

    def step(t):
        dust.update(t)
        u = t - a.snap
        gl.energy = 210 * (G.ss(u, 0, .10) * math.exp(-max(0, u) * 1.1) + .18 * G.ss(u, 0, .3)) if u > 0 else 0
        go.location = a.root.matrix_local @ V3((-.05, 0, -.25))
        cam = sc.camera
        f = cam.rotation_euler.to_matrix() @ V3((0, 0, -1))
        d = cam.data.dof
        d.use_dof, d.aperture_fstop = True, .42
        d.focus_distance = (V3((-.4, -.4, 8.4)) - cam.location).dot(f)
        dist = 95
        bd.location = cam.location + f * dist
        bd.rotation_euler = cam.rotation_euler
        s = dist * 36 / cam.data.lens * 1.12
        bd.scale = (s, s * 9 / 16, 1)
    return step


KEEP = {}


def make():
    KEEP["a"] = Chocolate()
    return KEEP["a"]


def push(t):
    u = G.ss(t, -.2, 3.2)
    return (-11. + 19 * u, -44 + 7.5 * u - 2 * abs(2 * u - 1) ** 2, 19.5 - 4.5 * u), (.4, 0, 6.3 + 1.2 * u), 58


G.SCENE["Chocolate"] = scene
G.VIEWS["Chocolate"] = [((-1.5, -44, 18.), (.3, 0, 7.0), 60), ((-7.5, -17.5, 15.5), (-1.4, -.4, 8.3), 72), ((13.5, -19, 17), (3.4, 0, 8.4), 75), ((3.0, -15, 10.8), (-1.2, .2, 8.2), 85)]
G.MVIEW["Chocolate"] = push

if __name__ == "__main__" and "--" in sys.argv:
    av = sys.argv[sys.argv.index("--") + 1:]
    G._demo("Chocolate", os.path.abspath(av[1]), av[2] if len(av) > 2 else "still", int(av[3]) if len(av) > 3 else 960, make)
