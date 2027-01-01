"""颶風（長片「能量」第 7 位，A HURRICANE, ONE DAY）。1 單位＝1 公里；颶風眼在 (0,0,0) 的海面，地球中心在 (0,0,-6371)，北在 +Y。
    import craft_hurricane as H; a = H.Hurricane(); a.update(t)      # t＝影片秒（縮時：眼牆約 15 秒轉一圈）
試片：blender -b --factory-startup -noaudio -P craft_hurricane.py -- Hurricane 輸出資料夾 [check|still|motion] [寬]
雲不是貼圖也不是體積：極座標網格（越靠眼牆越密），每格用 numpy 算真的高度，低角度太陽打出真的影子。
差速旋轉：越靠眼越快。紋理只准被扯 PERIOD 秒就換一份新的，兩份交叉淡接（flow map），不會越捲越爛。
北半球：逆時針轉，雨帶往內捲的方向也是逆時針；頂上的卷雲往外、順時針彎。
尺寸：眼直徑約 40 km、雲頂約 16 km、雨帶到 600 km（NOAA AOML Hurricane FAQ 的一般大小）；高度放大 EX 倍才看得到起伏。"""
import math
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _craft as C  # noqa: E402
import craft_giants as G  # noqa: E402
import craft_peaks as K  # noqa: E402
import craft_people as P  # noqa: E402
import craft_saturn as S  # noqa: E402

TAU, V3, ss, nss = C.TAU, Vector, G.ss, G.nss
RE, LON, LAT = 6371., -72.5, 25.5                                 # 擺在佛羅里達東邊的大西洋，不是任何一個真的颶風
SUN = C._unit(np.array((-.80, .30, .27)))                         # 太陽壓低：雲頂和眼牆拉出長影子，近看才不會像一片雪地
SPIRAL = float(os.environ.get("HUR_SPIRAL", "0"))                 # 螺旋溝的深度（公里，放大前）；0＝沒有
PERIOD, PITCH, EX = 2.8, 1 / math.tan(math.radians(15)), 1.15


# ---------------------------------------------------------------- 可以無縫接的雜訊圖
def worley(n, cells, seed):
    """1−最近點距離：一顆一顆鼓起來的積雲頂（一般雜訊只會像皺掉的紙）。四邊接得起來。"""
    r = np.random.default_rng(seed)
    q = r.random((cells, cells, 2))
    g = (np.arange(n) + .5) / n * cells
    X, Y = np.meshgrid(g, g, indexing="ij")
    ix, iy = X.astype(int), Y.astype(int)
    d = np.full((n, n), 9., "f")
    for a in (-1, 0, 1):
        for b in (-1, 0, 1):
            c = q[(ix + a) % cells, (iy + b) % cells]
            d = np.minimum(d, np.hypot(ix + a + c[..., 0] - X, iy + b + c[..., 1] - Y))
    return np.clip(1 - d, 0, 1).astype("f")


def cloudtex(n, base, octs, seed, gain=.5):
    o, a, s = np.zeros((n, n), "f"), 1., 0.
    for i in range(octs):
        o += a * worley(n, base * 2 ** i, seed + i); s += a; a *= gain
    o /= s
    return (o - o.mean()) / o.std()


def fogtex(n, seed, slope=1.7, lo=2):
    """高斯雜訊（頻譜 1/f^slope）：大塊的濃淡、扭曲用。"""
    f = np.hypot(*np.meshgrid(np.fft.fftfreq(n) * n, np.fft.rfftfreq(n) * n, indexing="ij"))
    w = np.where(f >= lo, 1 / np.maximum(f, 1) ** slope, 0)
    o = np.fft.irfft2(np.fft.rfft2(np.random.default_rng(seed).normal(size=(n, n))) * w, s=(n, n))
    return ((o - o.mean()) / o.std()).astype("f")


def look(T, u, v):
    """雙線性取樣，u、v 以「圖」為單位，會繞回。"""
    n = len(T)
    x, y = (u % 1) * n, (v % 1) * n
    i, j = x.astype(np.int32), y.astype(np.int32)
    f, g = (x - i).astype("f"), (y - j).astype("f")
    i, j, k, l_ = i % n, j % n, (i + 1) % n, (j + 1) % n
    return (T[i, j] * (1 - f) + T[k, j] * f) * (1 - g) + (T[i, l_] * (1 - f) + T[k, l_] * f) * g


def box(A, a, b):
    """盒狀模糊（列 a 格、角度 b 格），角度方向會繞回。"""
    c = np.cumsum(np.concatenate([A[:, -b:], A, A[:, :b + 1]], 1), 1, dtype="d")
    A = (c[:, 2 * b + 1:] - c[:, :-2 * b - 1])[:, :A.shape[1]] / (2 * b + 1)
    p = np.concatenate([np.repeat(A[:1], a + 1, 0), A, np.repeat(A[-1:], a, 0)], 0)
    c = np.cumsum(p, 0)
    return ((c[2 * a + 1:] - c[:-2 * a - 1]) / (2 * a + 1)).astype("f")


def globe(r, th, h):
    """離眼 r 公里、方位 th、高 h → 貼著地球弧面的座標。"""
    a = r / RE
    return np.stack([np.sin(a) * np.cos(th) * (RE + h), np.sin(a) * np.sin(th) * (RE + h), np.cos(a) * (RE + h) - RE], -1)


def omega(r):
    """角速度（弧度／影片秒）：眼裡像唱盤一起轉，眼牆外越遠越慢。"""
    return np.where(r < 28, .66 * (.62 + .38 * nss(r, 6, 28)), .66 * (28 / np.maximum(r, 28)) ** .95)


class Hurricane:
    clip, near = 30000., 1.
    t0, dt, tstill = 0., 1.1, 6.2
    speed = 0.
    rimfix = int(os.environ.get("HUR_RIMFIX", "1"))

    def __init__(self, q=1.):
        # 半徑：眼牆 0.2 km 一圈，外圍 1.2 km 一圈
        seg = [(0.4, 13, 22), (13, 50, 190), (50, 250, 330), (250, 720, 330)]
        r = np.concatenate([np.linspace(a, b, max(4, int(n * q)), endpoint=False) for a, b, n in seg] + [[720.]])
        ker = np.ones(15) / 15
        r[8:-8] = np.convolve(r, ker, "same")[8:-8]                                             # 疏密交界不要突然變
        self.r, self.nt = r.astype("f"), int(2400 * q)
        nr, nt = len(r), self.nt
        th = np.arange(nt) * TAU / nt
        R, TH = np.meshgrid(r, th, indexing="ij")
        self.R, self.TH = R.astype("f"), TH.astype("f")
        ln = np.log(np.maximum(R, 4.))
        psi = TH + PITCH * ln
        X, Y = R * np.cos(TH), R * np.sin(TH)
        A1, A2, F1, F2 = cloudtex(1024, 8, 5, 11), cloudtex(1024, 9, 4, 31, .50), fogtex(1024, 3), fogtex(1024, 7, 1.35, 3)
        wx, wy = 9 * look(F1, X / 420, Y / 420), 9 * look(F1, Y / 420 + .37, X / 420 + .11)
        # 會被風扯的細節：0 大團 1 小團 2 順著雨帶的長絲 3 濃淡
        out_ = nss(R, 90, 190)                                                                   # 外圍的雲團順著雨帶拉長，螺旋才讀得出來
        along = look(A2, psi * 5 / TAU + .03 * look(F1, X / 260, Y / 260), ln * 1.15)
        self.D = np.stack([look(A1, (X + wx) / 260, (Y + wy) / 260) * (1 - .75 * out_) + along * .85 * out_, look(A2, (X + wy) / 95, (Y + wx) / 95),
                           look(F2, psi * 3 / TAU, ln * .16 * 3 + .1 * look(F1, X / 300, Y / 300)), look(F1, X / 330 + .2, Y / 330)], -1).astype("f")
        # 不會被扯散的大形：整片一起慢慢轉
        w = .13 * look(F1, X / 1300 + .6, Y / 1300 + .3) + .06 * look(F2, X / 420, Y / 420)
        # 兩條主雨帶（粗細隨角度變）、外圍再生出兩條細的；每條自己一段濃一段淡，才不像畫上去的漩渦
        ln2 = look(F1, psi / TAU, ln * .35)
        bandf = lambda m, ph, wid: np.exp(-((((m * psi + ph + m * w * 2.2) / TAU + .5) % 1 - .5) / (m * wid / TAU)) ** 2)
        arm = np.maximum.reduce([bandf(1, 0., .60 + .16 * ln2), .95 * bandf(1, 2.95, .44 + .13 * ln2) * nss(R, 120, 220),
                                 .80 * bandf(1, 4.55, .22) * nss(R, 230, 330), .78 * bandf(1, 1.45, .20) * nss(R, 260, 380)])
        arm = arm + .10 * look(F2, X / 260, Y / 260) + .10 * ln2
        out = nss(R + 60 * look(F1, X / 700, Y / 700), 700, 430)
        cdo = nss(R + 34 * look(F1, X / 330 + .5, Y / 330 + .5) + 26 * (np.cos(psi + w) * -.5), 265, 130)
        self.M = np.stack([np.clip(arm, 0, 1.3) * out, cdo], -1).astype("f")
        self.wallj = (1.1 * look(F1, 2 * TH / TAU, 0 * R + .21) + .7 * look(F2, 5 * TH / TAU, R / 90)).astype("f")
        self.lowf = look(A1, X / 90 + .13, Y / 90 + .4).astype("f")
        self.w = omega(r)
        i = np.arange((nr - 1) * nt).reshape(nr - 1, nt)
        F = np.stack([i, i + nt, np.roll(i, -1, 1) + nt, np.roll(i, -1, 1)], -1).reshape(-1, 4)
        self.o = o = self._mesh("storm", nr * nt, F)
        for nm, kd in (("p1", "FLOAT_VECTOR"), ("p2", "FLOAT_VECTOR"), ("wt", "FLOAT"), ("cov", "FLOAT"), ("cav", "FLOAT"), ("hot", "FLOAT"), ("shd", "FLOAT")):
            o.data.attributes.new(nm, kd, "POINT")
        o.data.materials.append(self._cloud())
        self._sunrays()
        self._cirrus()
        self._puffs()
        rng = np.random.default_rng(4)                                                          # 眼牆和雨帶裡的閃電：(時刻, 半徑, 方位, 大小)
        n = 90
        self.bolt = np.stack([rng.uniform(0, 30, n), np.where(rng.random(n) < .45, rng.uniform(34, 70, n), rng.uniform(120, 430, n)), rng.uniform(0, TAU, n), rng.uniform(6, 15, n)], 1)

    @staticmethod
    def _mesh(name, nv, F):
        me = bpy.data.meshes.new(name)
        me.vertices.add(nv); me.loops.add(F.size); me.polygons.add(len(F))
        me.loops.foreach_set("vertex_index", F.astype(np.int32).ravel())
        me.polygons.foreach_set("loop_start", np.arange(len(F), dtype=np.int32) * 4)
        me.update()
        me.polygons.foreach_set("use_smooth", np.ones(len(F), bool))
        o = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(o)
        return o

    def _sunrays(self):
        """雲影自己算：每個點沿太陽方向取 16 個距離，格點不動所以索引只算一次，每格查表就好（陰影貼圖近景一格要好幾分鐘）。"""
        nr = len(self.r)
        R, T = self.R[::2, ::2], self.TH[::2, ::2]
        X, Y, h = R * np.cos(T), R * np.sin(T), np.hypot(SUN[0], SUN[1])
        self.ray, self.rayd = [], np.geomspace(1.2, 62, 16)
        for d in self.rayd:
            x, y = X + SUN[0] / h * d, Y + SUN[1] / h * d
            i = np.interp(np.hypot(x, y), self.r, np.arange(nr)).astype(np.int32)
            j = (np.arctan2(y, x) / TAU * self.nt).astype(np.int32) % self.nt
            self.ray.append((i * self.nt + j).astype(np.int32))
        self.slope = SUN[2] / h

    def _keep(self, s):
        self.sh_ = s
        return s

    def shadow(self, H):
        f, h0 = H.ravel() * EX, H[::2, ::2] * EX
        s = np.zeros_like(h0)
        for d, i in zip(self.rayd, self.ray):
            s = np.maximum(s, (f[i] - h0 - d * self.slope) / (.35 + .045 * d))
        s = np.clip(s, 0, 1)
        s = (np.roll(s, 1, 1) + 2 * s + np.roll(s, -1, 1)) / 4
        o = np.repeat(np.repeat(s, 2, 0), 2, 1)[:H.shape[0], :H.shape[1]].copy()
        o[1:-1] = (o[:-2] + 2 * o[1:-1] + o[2:]) / 4
        return o

    def _puffs(self, n=16500):
        """眼牆和雲頂上的軟雲團：面向鏡頭的受光軟片（craft_saturn.Billow），跟著氣流轉。高度場只給大形，近看的「軟」靠它。"""
        r = np.random.default_rng(14)
        k = r.random(n)
        self.pr = np.where(k < .46, r.uniform(17, 41, n), np.where(k < .74, r.uniform(31, 50, n), np.where(k < .88, r.uniform(48, 80, n), r.uniform(75, 170, n))))
        self.pq, self.pl_, self.pp = r.uniform(0, TAU, n), r.uniform(2.6, 4.6, n), r.random(n)
        self.ps = np.clip(r.lognormal(0, .45, n), .4, 2.4) * np.where(self.pr < 40, 1.25, np.where(self.pr < 75, 1.9, 3.1))
        self.B = S.Billow(n, SUN, 15, col=((.075, .135, .265), (.97, .955, .94)), planes=(0., 0.))

    def flow(self, t, H=None):
        H = getattr(self, "H", None) if H is None else H
        if H is None:
            H = self.height(t)[0]
        u = t / self.pl_ + self.pp
        f = u - np.floor(u)
        q = self.pq + 2.4 * np.floor(u) + omega(self.pr) * f * self.pl_ * .8 + .17 * t
        rr = self.pr - 1.2 * f * nss(self.pr, 40, 20)
        i = np.clip(np.interp(rr, self.r, np.arange(len(self.r))).astype(int), 0, len(self.r) - 1)
        j = (q / TAU * self.nt).astype(int) % self.nt
        s = self.ps * (.72 + .55 * f)
        i2 = np.minimum(i + 6, len(self.r) - 1)                                                   # 沿雲面的法線往外推，片子才不會插進陡牆被切出直邊
        sl = np.clip((H[i2, j] - H[i, j]) * EX / np.maximum(self.r[i2] - self.r[i], .1), 0, 2.2)
        nn = 1 / np.sqrt(1 + sl * sl)
        rr = rr - s * .85 * sl * nn
        h = H[i, j] * EX + s * (.05 + .55 * (1 - nn)) + .9 * f * nn
        sh = self.sh_[i, j] if hasattr(self, "sh_") else 0 * h
        return dict(p=globe(rr, q, h), s=s, a=.80 * np.sin(math.pi * f) ** .8 * nss(h, 1.2, 3.5), h=0 * h, d=np.clip(1.05 * sh + .30 * nss(h, 12, 3) + nss(self.pr, 46, 38) * (.20 + .20 * np.sin(h * 1.55 + 1.3 * np.sin(3 * q) + 5 * self.pp * .25)), 0, 1))

    def _roll(self, A, sh):
        """每一圈各自往前轉 sh[r] 弧度（小數格線性內插）。"""
        nt = self.nt
        x = (-sh / TAU * nt)
        i = np.floor(x).astype(int)
        f = (x - i).astype("f")[:, None, None]
        j = (np.arange(nt)[None] + i[:, None]) % nt
        k = np.arange(len(sh))[:, None]
        B = A[k, j]
        return B + f * (np.roll(B, -1, 1) - B)

    def wind(self, t):
        out, W = 0., []
        self.sh = []
        for q in (0., .5):
            u = t / PERIOD + q
            c, f = math.floor(u), u - math.floor(u)
            sh = self.w * (f - .5) * PERIOD + .17 * t + 2.4 * c + 1.1 * q                        # 每一輪換一段不同的紋理
            wt = .5 - .5 * math.cos(TAU * f)
            self.sh.append(sh)
            W.append(wt)
            out = out + wt * self._roll(self.D, sh)
        return out / math.sqrt(W[0] ** 2 + W[1] ** 2), W[0]

    def height(self, t):
        D, wt = self.wind(t)
        M = self._roll(self.M, np.full(len(self.r), .17 * t))
        big, sm, fil, den = (D[..., i] for i in range(4))
        R = self.R
        rib = self._roll(self.wallj[..., None], self.w * t * .8)[..., 0]
        rr = R + rib * nss(R, 6, 20) + .25 * sm * nss(R, 12, 24) * nss(R, 60, 40)
        x = np.clip((rr - 15.5) / 19., 0, 1)
        wall = (1 - (1 - x) ** 1.75)                                                            # 體育場形：越往上越往外敞開
        arm, cdo = M[..., 0], M[..., 1]
        boil = 1 + .30 * np.sin(1.1 * t + 2.6 * den)                                              # 對流塔一鼓一鼓往上冒
        top = 15.6 - 3.4 * nss(R, 45, 260)
        rough = .30 + .70 * nss(R, 70, 200)
        core = wall * (top + rough * (.62 * big * boil + .34 * sm) + .55 * fil * nss(R, 40, 90))
        band = nss(arm + .13 * fil + .10 * den + .05 * sm, .22, 1.02) * nss(R, 46, 82)                          # 雨帶不准伸進眼睛裡
        bh = band * (8.6 + 1.5 * big * boil + .45 * sm + 1.1 * fil)
        lowc = nss(self.lowf * .45 + .35 * sm + .45 * den + .35 * fil + 1.7 * arm, 1.25, 2.4) * nss(R, 60, 140)
        lh = lowc * (1.6 + .7 * sm)
        fil = fil * nss(R, 7, 17)
        eye = (.42 + .10 * sm + .16 * fil) * nss(R, 34, 16)
        cd = cdo * nss(R, 15, 17)
        H = np.maximum(np.maximum(core * nss(cd, .02, .55), bh), np.maximum(lh, eye))
        cov = np.maximum(np.maximum(nss(cd + .10 * fil, .10, .40), nss(band, .04, .42)), np.maximum(lowc * .92, nss(sm * .55 + fil * .7 - .30, -.2, .9) * nss(R, 30, 14) * nss(R, 1.5, 5)))
        H = np.maximum(H, .15)
        self.grv = 0.
        if SPIRAL:                                                                              # 螺旋溝：雲頂一條條往眼裡捲的暗溝，跟著眼牆一起轉，近看才看得出在轉（不然像一片雪殼）
            sp = np.sin(3 * (self.TH - .50 * t) + 3 * PITCH * .55 * np.log(np.maximum(R, 1.)) + 1.5 * sm + .8 * den)
            self.grv = nss(sp, .35, .92) * nss(R, 19, 30) * nss(R, 150, 70)
            H = H - SPIRAL * self.grv * nss(H, 4, 9)
        far = nss(R, 70, 130)                                                                   # 雨帶磨掉直立的柱子：從太空看是一床絨毛，不是爆米花
        H = H + far * (box(H, 3, 4) - H) * .75
        inn = nss(R, 62, 40)                                                                     # 眼牆是陡坡，細雜訊會被拉成一根根尖刺：先抹平，細節交給凹凸
        H = H + inn * (box(H, 5, 16) - H) * .93
        return H.astype("f"), cov.astype("f"), wt

    def update(self, t):
        H, cov, wt = self.height(t)
        self.H = H
        a = 5
        cav = np.clip((H - box(H, a, 7)) / 1.6, -1, 1) + .7 * np.clip((H - box(H, 26, 30)) / 5., -1, 1)
        cav = np.where(self.R < 45, cav * .6 - .35 * nss(self.R, 42, 14) * (1 - H / 16), cav)
        cav = cav - .55 * self.grv
        o, nt = self.o, self.nt
        P.setv(o, globe(self.R, self.TH, H * EX))
        A = o.data.attributes
        for nm, sh in zip(("p1", "p2"), self.sh):
            q = self.TH - sh[:, None]
            A[nm].data.foreach_set("vector", np.stack([self.R * np.cos(q), self.R * np.sin(q), H * EX * 1.3 * nss(self.R, 70, 44)], -1).astype("f").ravel())    # 眼牆是陡坡：紋理座標要加高度，不然會被拉成一條條直絲
        cam = bpy.context.scene.camera
        dim = 1.
        v = float(nss(cam.location.z, 60, 24)) if cam else 0.                                    # 鏡頭掉進眼裡：底殼不准破洞；牆頂那圈底殼收掉，輪廓只留軟雲團
        if v > 0:
            w_ = nss(self.R, 66, 48) * nss(self.R, 13, 16.5)
            cov = cov * (1 - v * w_) + v * w_ * 1.75
            if self.rimfix:                                                                       # 牆腳：雲量跟著高度走。只照半徑補的話，眼底零碎的低雲爬上陡牆會被拉成一根根直條
                cov = np.maximum(cov, v * 1.75 * nss(H, .75, 2.1) * nss(self.R, 30, 22))
            top = nss(H + 1.1 * nss(self.R, 24, 32) + 2.6 * self.lowf, 5.5, 13.4) * nss(self.R, 80, 62)
            cov = np.where(self.R > 24, cov * (1 - v * top) - .6 * v * top, cov)
            dim = (1 - .70 * v * w_) * np.where(self.R > 24, 1 - v * top, 1)                      # 影子那一層也有自己的透明度：不一起收掉，牆頂會留一條直邊
        hot = np.zeros_like(H)
        for b, r, th, s in self.bolt:
            u = t - b
            if 0 <= u < .5:
                k = math.exp(-u / .09) + .7 * math.exp(-max(0, u - .17) / .07) * (u > .17)
                q = th + omega(np.array(r)) * u + .2 * t * 0
                i0, i1 = np.searchsorted(self.r, (r - 3 * s, r + 3 * s))
                d2 = self.R[i0:i1] ** 2 + r * r - 2 * self.R[i0:i1] * r * np.cos(self.TH[i0:i1] - q)
                hot[i0:i1] += k * np.exp(-d2 / (s * s))
        for nm, v in (("wt", np.full(H.size, wt, "f")), ("cov", cov), ("cav", cav), ("hot", hot), ("shd", self._keep(self.shadow(H)) * dim)):
            A[nm].data.foreach_set("value", np.asarray(v, "f").ravel())
        o.data.update()
        q = self.cth - .018 * t
        ln = np.log(self.cr)
        s = q - 1.15 * ln                                                                       # 流出的卷雲：往外、順時針彎
        P.attr(self.ci, "cp", np.stack([np.cos(s), np.sin(s), ln * .9 - .030 * t], -1), "FLOAT_VECTOR")
        self.ci.data.update()
        self.B.update(t, self.flow(t, H), 1e9)

    # ------------------------------------------------------------ 材質
    def _cloud(self):
        k = G.Nodes("h_cloud")
        p, q, w = k.attr("p1", "Vector"), k.attr("p2", "Vector"), k.attr("wt")
        def two(sc, det, ro):
            m = k.N.new("ShaderNodeMix")
            m.data_type = "FLOAT"
            k.put(m.inputs[0], w); k.put(m.inputs[2], k.noise(q, sc, det, ro)); k.put(m.inputs[3], k.noise(p, sc, det, ro))
            return m.outputs[0]
        a, b = two(.16, 5, .55), two(.75, 3, .55)
        fine = k.math("ADD", k.math("MULTIPLY", a, .65), k.math("MULTIPLY", b, .35))
        cav = k.math("ADD", k.attr("cav"), k.math("MULTIPLY", k.math("SUBTRACT", fine, .5), 2.2))
        shd = k.attr("shd")
        k.put(k.b.inputs["Base Color"], k.mix(k.rng(k.attr("cov"), .10, .34), (.003, .010, .026), k.mix(k.math("MULTIPLY", shd, .80), k.mix(k.rng(cav, -1.1, .55), (.46, .55, .69), (.97, .965, .955)), (.150, .205, .310))))     # 沒有雲的地方只是雲影落在海上：深藍，不是灰
        k.b.inputs["Roughness"].default_value, k.b.inputs["Specular IOR Level"].default_value = 1., 0.
        k.put(k.b.inputs["Normal"], k.bump(a, .55, 3.4, k.bump(b, .22, .7)))
        k.put(k.b.inputs["Emission Color"], (.72, .80, 1.))
        k.put(k.b.inputs["Emission Strength"], k.math("MULTIPLY", k.attr("hot"), 1.3))
        cov = k.attr("cov")
        k.put(k.b.inputs["Alpha"], k.math("MAXIMUM", k.rng(k.math("ADD", cov, k.math("MULTIPLY", k.math("SUBTRACT", fine, .5), 1.5)), .22, .74), k.math("MULTIPLY", shd, .5)))
        k.m.surface_render_method = "DITHERED"
        return k.m

    def _cirrus(self):
        nr, nt = 160, 720
        r, th = np.meshgrid(np.linspace(75, 760, nr), np.arange(nt) * TAU / nt, indexing="ij")
        self.cr, self.cth = r.ravel(), th.ravel()
        i = np.arange((nr - 1) * nt).reshape(nr - 1, nt)
        F = np.stack([i, i + nt, np.roll(i, -1, 1) + nt, np.roll(i, -1, 1)], -1).reshape(-1, 4)
        self.ci = o = self._mesh("cirrus", nr * nt, F)
        P.setv(o, globe(self.cr, self.cth, (17.2 - 3 * nss(self.cr, 200, 700)) * EX))
        P.attr(o, "fade", nss(self.cr, 85, 210) * nss(self.cr, 740, 380))
        k = G.Nodes("h_cirrus")
        c = k.attr("cp", "Vector")
        a = k.noise(c, 3.4, 9, .62, (1, 1, .35))
        b = k.noise(c, 1.3, 3, .5)
        al = k.math("MULTIPLY", k.math("MULTIPLY", k.rng(a, .46, .74), k.rng(b, .38, .62)), k.math("MULTIPLY", k.attr("fade"), .62))
        k.b.inputs["Base Color"].default_value = (.93, .95, 1, 1)
        k.b.inputs["Roughness"].default_value, k.b.inputs["Specular IOR Level"].default_value = 1., 0.
        k.put(k.b.inputs["Alpha"], al)
        k.m.surface_render_method = "BLENDED"
        o.data.materials.append(k.m)
        o.visible_shadow = False

    def check(self):
        for t in (0., 3.5, 6.99, 7.01):
            H, cov, _ = self.height(t)
            print("TRIS CHECK t=%.2f 高 %.1f–%.1f km｜覆蓋 %.2f｜眼底 %.1f 眼牆 %.1f" % (t, H.min(), H.max(), cov.mean(), H[self.r < 10].mean(), H[(self.r > 42) & (self.r < 60)].mean()))
        d = [self.height(3 + i / 60)[0] for i in range(4)]
        e = [np.abs(b - a) for a, b in zip(d, d[1:])]
        print("TRIS CHECK 每格高度變化 平均 %.3f 99.9%% %.3f km；換紋理前後 %.3f" % (np.mean(e), np.percentile(e[0], 99.9), np.abs(self.height(6.995)[0] - self.height(7.005)[0]).mean()))


# ---------------------------------------------------------------- 地球、大氣、星星
STAR = []


def self_fade(k):
    """星星只在大氣光帶上面：門檻隨鏡頭高度走（越高、地平線越低），demo／成片每格呼叫 horizon(鏡頭高度)。"""
    z, v = k.N.new("ShaderNodeSeparateXYZ"), k.N.new("ShaderNodeValue")
    k.L.new(k.N.new("ShaderNodeTexCoord").outputs["Generated"], z.inputs[0])
    STAR[:] = [v.outputs[0]]
    return k.math("MULTIPLY", k.math("MULTIPLY", k.rng(k.math("SUBTRACT", z.outputs[2], v.outputs[0]), 0., .07), .6), k.math("SUBTRACT", 1., blue(k)))


def blue(k):
    """鏡頭掉進大氣裡，天空就變藍（星星同時消失）。"""
    if len(STAR) < 2:
        STAR.append(k.N.new("ShaderNodeValue").outputs[0])
    return STAR[1]


def horizon(h):
    if len(STAR) > 1:
        STAR[1].default_value = float(nss(h, 78, 16))
    for s in STAR[:1]:
        s.default_value = -math.sqrt(max(0., 1 - ((RE + 90) / (RE + max(h, 90.01))) ** 2)) + .004


def scene():
    sc = bpy.context.scene
    here = os.path.dirname(os.path.abspath(__file__))
    w = bpy.data.worlds.new("space")
    sc.world, w.use_nodes = w, True
    bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
    k = G.Nodes.__new__(G.Nodes)
    k.N, k.L, k.m = w.node_tree.nodes, w.node_tree.links, w
    vo = k.N.new("ShaderNodeTexVoronoi")
    vo.inputs["Scale"].default_value = 150
    k.L.new(k.N.new("ShaderNodeTexCoord").outputs["Generated"], vo.inputs["Vector"])
    k.L.new(k.mix(k.math("MULTIPLY", k.rng(vo.outputs["Distance"], .10, .03), self_fade(k)), k.mix(k.math("MULTIPLY", blue(k), k.N.new("ShaderNodeLightPath").outputs["Is Camera Ray"]), (.0012, .0018, .004), (.055, .165, .46)), (.8, .88, 1.)), bg.inputs[0])
    K.sunlamp(tuple(SUN), (1., .925, .82), 5.4, .009, False)
    K.sunlamp((.35, -.45, .82), (.46, .66, 1.), .50, .5, False)
    # 地球弧面：極座標，中間密
    nr, nt = 420, 720
    a = np.linspace(0.0004, 1, nr) ** 1.5 * .75
    A, TH = np.meshgrid(a, np.arange(nt) * TAU / nt, indexing="ij")
    A, TH = A.ravel(), TH.ravel()
    i = np.arange((nr - 1) * nt).reshape(nr - 1, nt)
    F = np.stack([i, i + nt, np.roll(i, -1, 1) + nt, np.roll(i, -1, 1)], -1).reshape(-1, 4)
    lo, la = math.radians(LON), math.radians(LAT)
    up = np.array([math.cos(la) * math.cos(lo), math.cos(la) * math.sin(lo), math.sin(la)])
    ea = np.array([-math.sin(lo), math.cos(lo), 0.])
    no = np.cross(up, ea)
    D = np.stack([np.sin(A) * np.cos(TH), np.sin(A) * np.sin(TH), np.cos(A)], -1)
    geo = D[:, :1] * ea + D[:, 1:2] * no + D[:, 2:] * up
    e = Hurricane._mesh("earth", nr * nt, F)
    P.setv(e, D * RE - (0, 0, RE))
    P.attr(e, "geo", geo, "FLOAT_VECTOR")
    k = G.Nodes("h_earth")
    p = k.attr("geo", "Vector")
    ev = k.N.new("ShaderNodeTexEnvironment")
    ev.image = bpy.data.images.load(os.path.join(here, "_cache", "earth_mask.png"))
    ev.image.colorspace_settings.name = "Non-Color"
    wv = p
    for s_, am in ((30., .012), (130., .005)):
        nn = k.N.new("ShaderNodeTexNoise")
        nn.inputs["Scale"].default_value, nn.inputs["Detail"].default_value, nn.inputs["Roughness"].default_value = s_, 9, .62
        k.L.new(p, nn.inputs["Vector"])
        m1, m2 = k.N.new("ShaderNodeVectorMath"), k.N.new("ShaderNodeVectorMath")
        m1.operation, m2.operation = "SUBTRACT", "MULTIPLY_ADD"
        k.L.new(nn.outputs["Color"], m1.inputs[0]); m1.inputs[1].default_value = (.5,) * 3
        k.L.new(m1.outputs[0], m2.inputs[0]); m2.inputs[1].default_value = (am,) * 3
        k.L.new(wv, m2.inputs[2]); wv = m2.outputs[0]
    k.L.new(wv, ev.inputs[0])
    sh = k.math("ADD", ev.outputs[0], k.math("MULTIPLY", k.math("SUBTRACT", k.noise(p, 70, 12, .62), .5), .30))
    land = k.rng(sh, .49, .52)
    gr = k.mix(k.rng(k.noise(p, 45, 10, .65), .35, .66), (.035, .072, .020), (.155, .140, .070))
    gr = k.mix(k.math("MULTIPLY", k.rng(k.noise(p, 210, 8, .68), .42, .62), .6), gr, (.030, .045, .022))
    sea = k.mix(k.rng(sh, .30, .53), (.0035, .016, .050), (.012, .105, .130))                     # 巴哈馬那種淺灘
    sea = k.mix(k.math("MULTIPLY", k.rng(k.noise(p, 24, 6, .6), .4, .7), .35), sea, (.006, .036, .080))
    k.put(k.b.inputs["Base Color"], k.mix(land, sea, gr))
    k.put(k.b.inputs["Roughness"], k.rng(land, 0, 1, .42, .95))
    k.put(k.b.inputs["Specular IOR Level"], k.rng(land, 0, 1, .32, .03))
    e.data.materials.append(k.m)
    # 遠處的零星雲：颶風外圍開始才有
    c = Hurricane._mesh("farcloud", nr * nt, F)
    P.setv(c, D * (RE + 5) - (0, 0, RE))
    P.attr(c, "geo", geo, "FLOAT_VECTOR")
    P.attr(c, "far", nss(A * RE, 430, 900))
    k = G.Nodes("h_far")
    p = k.attr("geo", "Vector")
    big, f1, f2 = k.noise(p, 7, 5, .55), k.noise(p, 38, 12, .68), k.noise(p, 260, 8, .66)
    d = k.math("ADD", k.math("ADD", k.math("MULTIPLY", big, .55), k.math("MULTIPLY", f1, .35)), k.math("MULTIPLY", f2, .28))
    k.put(k.b.inputs["Base Color"], k.mix(k.rng(f2, .3, .62), (.52, .60, .72), (.95, .95, .95)))
    k.b.inputs["Roughness"].default_value, k.b.inputs["Specular IOR Level"].default_value = 1., 0.
    k.put(k.b.inputs["Normal"], k.bump(d, .8, 26.))
    k.put(k.b.inputs["Alpha"], k.math("MULTIPLY", k.math("MULTIPLY", k.rng(d, .585, .70), k.attr("far")), .95))
    k.m.surface_render_method = "DITHERED"
    c.data.materials.append(k.m)
    # 大氣：比地面高 90 km 的殼，看過去越斜越厚
    H = 90.
    s = Hurricane._mesh("air", nr * nt, F)
    P.setv(s, D * (RE + H) - (0, 0, RE))
    k = G.Nodes("h_air")
    lw = k.N.new("ShaderNodeLayerWeight")
    lw.inputs[0].default_value = .5
    cs = k.math("SUBTRACT", 1., lw.outputs["Facing"])                                           # 視線和殼面法線的夾角餘弦；地平線＝.166
    edge = math.sqrt(1 - (RE / (RE + H)) ** 2)
    haze = k.math("MULTIPLY", k.math("POWER", 2.71828, k.math("MULTIPLY", cs, -7.5)), 1.25)
    rim = k.math("POWER", k.rng(cs, 0., edge * 1.02), 1.7)
    al = k.math("MULTIPLY", k.math("MULTIPLY", haze, rim), .95, True)
    col = k.mix(k.rng(cs, edge * .35, edge * 1.5), (.045, .16, .62), (.34, .60, 1.))
    em, tr, mx = k.N.new("ShaderNodeEmission"), k.N.new("ShaderNodeBsdfTransparent"), k.N.new("ShaderNodeMixShader")
    k.put(em.inputs[0], col); em.inputs[1].default_value = 1.05
    k.L.new(al, mx.inputs[0]); k.L.new(tr.outputs[0], mx.inputs[1]); k.L.new(em.outputs[0], mx.inputs[2])
    k.L.new(mx.outputs[0], next(x for x in k.N if x.type == "OUTPUT_MATERIAL").inputs[0])
    k.m.surface_render_method = "BLENDED"
    s.data.materials.append(k.m)
    for x in (c, s):
        x.visible_shadow = False


def dive(t):
    """從太空往下掉進颶風眼：距離照對數縮短，速度感才平均；同時繞著眼慢慢轉。"""
    u = ss(t, .2, 7.4)
    v = float(ss(t, 5.6, 9.8))                                                                  # 最後穿過洞口、停在眼裡抬頭看四周的雲牆
    d = math.exp(math.log(1500) + (math.log(74) - math.log(1500)) * u)
    el = math.radians(38 + 10 * math.sin(math.pi * u) + 6 * u)
    az = math.radians(-90 - 14 + 34 * u)
    tg = V3((60 * (1 - u), 120 * (1 - u) + 7 * u, 4 * u))
    p = V3((d * math.cos(el) * math.cos(az), d * math.cos(el) * math.sin(az), d * math.sin(el) - 30 * (1 - u)))
    p, tg = p + tg * (1 - u), tg
    p, tg = p.lerp(V3((3., -11.5, 8.5)), v), tg.lerp(V3((-2., 24., 10.5)), v)
    return tuple(p), tuple(tg), 30 - 4 * u - 7 * v


VIEW = [(1.2, ((-120, -1180, 760), (20, 60, -40), 34)), (9.6, dive), (3.2, ((0, -60, 2100), (0, 0, 0), 42)), (4.6, ((-60, -330, 95), (0, 40, 0), 30))]


def demo(out, mode, w):
    sc = bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    T = time.time()
    a = Hurricane(.5 if "lo" in mode else 1.)
    print("TRIS build %.1fs" % (time.time() - T))
    if "check" in mode:
        a.check()
    if not any(m in mode for m in ("still", "motion")):
        return
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera, cam.data.clip_start, cam.data.clip_end = cam, a.near, a.clip
    scene()
    sc.render.engine = "BLENDER_EEVEE"
    ev = sc.eevee
    ev.use_raytracing, ev.shadow_ray_count, ev.shadow_step_count, ev.shadow_pool_size = False, 1, 6, "512"
    ev.shadow_resolution_scale = .5                                                             # 近景不降這個，一格要好幾分鐘
    sc.view_settings.view_transform = "AgX"
    for lk in ("AgX - Medium High Contrast", "Medium High Contrast"):
        try:
            sc.view_settings.look = lk
            break
        except TypeError:
            pass
    sc.render.resolution_x, sc.render.resolution_y = w, w * 9 // 16
    os.makedirs(out, exist_ok=True)

    def shot(t, v, name, pc, sa):
        p, tg, lens = v(t) if callable(v) else v
        cam.location, cam.data.lens = V3(p), lens
        cam.rotation_euler = (V3(tg) - cam.location).to_track_quat("-Z", "Y").to_euler()
        q = time.time()
        a.update(t)
        horizon(cam.location.z)
        q1 = time.time()
        sc.render.resolution_percentage, ev.taa_render_samples = pc, sa
        sc.render.filepath = os.path.join(out, name)
        bpy.ops.render.render(write_still=True)
        print("TRIS %s 更新 %.1fs 算圖 %.1fs" % (name, q1 - q, time.time() - q1))
    for m in mode.split("+"):
        if m.startswith("still"):
            for i, (t, v) in enumerate(VIEW):
                if len(m) == 5 or str(i) in m[5:]:
                    shot(t, v, f"s{i}.png", 100, 32)
        if m == "motion":
            for i in range(9):
                t = .3 + i * 1.18
                shot(t, dive, f"m{i}.png", 50, 16)


if __name__ == "__main__" and "--" in sys.argv:
    av = sys.argv[sys.argv.index("--") + 1:]
    demo(os.path.abspath(av[1]), av[2] if len(av) > 2 else "still", int(av[3]) if len(av) > 3 else 960)
