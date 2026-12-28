"""量過最長的藍鯨，33.58 公尺（1909，雌性），頭朝上從海面立起來。放樣和皮膚沿用 craft_sea.py。
    import craft_bluewhale as W; a = W.BlueWhale(parent=None); a.update(t)      # 尾鰭缺口在 z=0，吻端 z=33.58
試片：blender -b --factory-startup -noaudio -P craft_bluewhale.py -- BlueWhale 輸出資料夾 check+still+motion [寬]
藍鯨的特徵：扁平寬圓的 U 形吻、吻中央一道稜、噴氣孔前的「擋水牆」、從下巴到肚臍的 55–88 道喉腹褶、
背鰭極小而且很後面（身長四分之三處）、藍灰底上大小不一的淡斑、尾柄粗、尾鰭約身長四分之一寬。
"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _craft as C  # noqa: E402
import craft_giants as G  # noqa: E402
import craft_sea as S  # noqa: E402
import craft_subs as B  # noqa: E402
from craft_giants import Nodes, V3, flat, obj, ss  # noqa: E402

TAU = C.TAU
LEN = 33.58
H = LEN / 2
sm = S.smooth
co = S.SpermWhale._co


def skin():
    """藍灰、大小兩層淡斑（邊緣破碎）、喉腹褶裡較深、腹面偏淡、濕亮。"""
    k = S.Nodes("blue_skin")
    p = k.rest()
    A = {}
    for n in ("pale", "shade", "pleat"):
        a = k.N.new("ShaderNodeAttribute")
        a.attribute_name = n
        A[n] = a.outputs["Fac"]
    big, m1, m2, fine = k.noise(p, .22, 5, .6), k.noise(k.rest((1, .6, 1)), 1.25, 9, .70, .5), k.noise(k.rest((1, .55, 1)), 4.2, 7, .68, .4), k.noise(k.rest((1, .30, 1)), 9, 6, .6)
    c = k.mix(k.ramp(big, .34, .66), (.040, .068, .098), (.082, .125, .165))
    c = k.mix(k.math("MULTIPLY", k.ramp(m1, .52, .60), .62), c, (.235, .300, .335))              # 大淡斑
    c = k.mix(k.math("MULTIPLY", k.ramp(m2, .57, .63), .50), c, (.28, .345, .37))                 # 小淡斑
    c = k.mix(k.math("MULTIPLY", k.ramp(m2, .40, .34), .45), c, (.030, .050, .075))
    c = k.mix(k.math("MULTIPLY", A["pale"], .42), c, (.235, .300, .315))
    c = k.mix(k.math("MULTIPLY", A["pleat"], .80), c, (.020, .030, .042))
    c = k.mix(k.math("MULTIPLY", A["shade"], .9), c, (.012, .014, .018))
    k.put(k.b.inputs["Base Color"], c)
    k.put(k.b.inputs["Roughness"], k.ramp(k.noise(p, 2.6, 6, .65), .3, .72, .20, .46))
    k.b.inputs["Coat Weight"].default_value, k.b.inputs["Coat Roughness"].default_value = .35, .20
    n = k.bump(fine, .22, .05)
    k.put(k.b.inputs["Normal"], k.bump(m2, .14, .04, n))
    return k.m


class BlueWhale:
    freq = .16
    t0, dt, tstill = 3., .42, 4.1
    RZ = math.radians(14)                                                   # 側 3/4 對鏡頭：嘴線、眼睛、胸鰭、肚子的褶都看得到

    def __init__(self, parent=None):
        self.root = B.empty("blue_whale", parent, (0, 0, H))
        self.root.rotation_euler = (math.pi / 2, 0, self.RZ)                      # +Y（吻）朝上、肚子朝 +Y 世界
        m = self.skin = skin()
        ys = [-16.4, -15.6, -14.2, -12, -9, -5, 0, 4, 8, 11, 13.4, 15.2, 16.3, H]
        rx = [1.15, .52, .40, .56, .98, 1.55, 1.98, 2.12, 2.10, 2.00, 1.78, 1.45, 1.12, 1.0]
        rt = [.05, .30, .56, .86, 1.20, 1.58, 1.84, 1.86, 1.62, 1.22, .86, .60, .46, .42]
        rb = [.05, .32, .60, .90, 1.20, 1.60, 2.00, 2.22, 2.14, 1.82, 1.36, .92, .62, .55]
        cz = [0, 0, 0, 0, 0, 0, 0, 0, 0, .02, .02, -.02, -.06, -.08]
        ee = [1.1, 1.5, 1.9, 2, 2, 2.05, 2.1, 2.15, 2.25, 2.35, 2.45, 2.4, 2.3, 2.2]
        fx, ft, fb, fc, fe = (S.curve(ys, v) for v in (rx, rt, rb, cz, ee))
        jaw = S.curve([8.6, 9.6, 10.6, 12.5, 14.6, 16.2, H + .1], [-1.05, -.72, -.34, -.10, -.02, -.06, -.10])     # 嘴線的高度

        def sec(Y, A):
            nose = (1 - np.clip((Y - 15.1) / (H - 15.1), 0, .9999) ** 2.3) ** (1 / 2.1)
            x, z = S.superellipse(A, fx(Y) * nose, ft(Y) * nose, fb(Y) * nose, fe(Y))
            up, low = np.clip(np.sin(A), 0, 1), np.clip(-np.sin(A), 0, 1)
            head = sm(Y, 9.6, 11.2)
            z = z - up ** 2 * .16 * head * (1 - up ** 24) * ft(Y) + 0
            z = z + up ** 60 * .13 * head * sm(-Y, -16.4, -15.4)              # 吻中央的稜
            z = z + .16 * up ** 8 * np.exp(-((Y + 13.2) / 1.6) ** 2) + low ** 14 * -.16 * np.exp(-((Y + 13.0) / 1.7) ** 2)       # 尾柄上下的稜
            return x, z + fc(Y)

        self.pl = None

        def relief(V, A):
            y, z = V[..., 1], V[..., 2]
            P = V.reshape(-1, 3)
            jl = jaw(y)
            r = .020 * S.fbm(P * [1, .5, 1], .9, 3).reshape(y.shape) + .006 * S.fbm(P * [1, .4, 1], 5., 4, 3).reshape(y.shape)
            # 下顎比上顎寬：嘴線以下往外鼓，嘴線本身是一道深溝
            hd = sm(y, 8.8, 10.4)
            r += .27 * hd * sm(-z, -jl + .0, -jl + .22) * np.abs(np.cos(A)) ** .5
            lip = np.exp(-((z - jl) / .045) ** 2) * hd * (np.abs(np.cos(A)) > .2)
            r -= .10 * lip
            # 喉腹褶：沿斷面等弧長的溝，到肚臍為止；溝往後會兩兩併起來
            arc = np.arctan2(V[..., 0] / np.maximum(.2, fx(y)), np.maximum(1e-3, -(z - fc(y))) / np.maximum(.2, fb(y)))       # 0＝腹中線
            low = sm(-z, -jl + .10, -jl + .34) * hd + (1 - hd) * sm(-(z + .98 - .03 * (8.8 - np.minimum(8.8, y))), 0, .30)
            zone = low * sm(y, -2.6, .2 + 0) * sm(-y, -H + .35, -H + 1.4)
            q = arc / math.pi * 58 * (1 + .012 * np.sin(y * .5)) + .10 * np.sin(y * .9 + arc * 5)
            g = np.abs(np.sin(math.pi * q / 1.))
            groove = (1 - g) ** 2.6
            r += zone * (.030 * g ** .7 - .055 * groove)
            # 噴氣孔前的擋水牆與孔
            d = np.sqrt((V[..., 0] / .55) ** 2 + ((y - 10.35) / .62) ** 2)
            top = np.sin(A) > 0
            r += top * (.20 * np.exp(-d ** 2.4) - .10 * np.exp(-((np.abs(V[..., 0]) - .13) / .055) ** 2 - ((y - 10.05) / .30) ** 2))
            # 眼窩
            e = np.sqrt(((y - 9.35) / .34) ** 2 + ((z + .56) / .20) ** 2)
            side = np.abs(np.cos(A))
            r += side * (.060 * np.exp(-((e - 1) / .5) ** 2) - .06 * np.exp(-(e / .6) ** 2))
            r += S.fillet(V, (6.95, -1.02), .72, .20, .34) * side
            return r * sm(-y, -H + .02, -H + .5)
        y = np.concatenate([np.linspace(-16.4, 15.0, 560), 15.0 + (H - 15.0) * np.sin(np.linspace(0, math.pi / 2, 90))[1:]])
        self.body = S.loft("blue_body", y, sec, m, self.root, 420, relief)
        V = co(self.body)
        x, yy, z = V.T
        jl = jaw(yy)
        S.paint_attr(self.body, "pale", sm(-z, .6, 1.7) * (.45 + .55 * sm(S.fbm(V, 1.1, 5), -.4, .5)) * sm(yy, -9, -3))
        arc = np.arctan2(x / np.maximum(.2, fx(yy)), np.maximum(1e-3, -(z - fc(yy))) / np.maximum(.2, fb(yy)))
        hd = sm(yy, 8.8, 10.4)
        low = sm(-z, -jl + .10, -jl + .34) * hd + (1 - hd) * sm(-(z + .98 - .03 * (8.8 - np.minimum(8.8, yy))), 0, .30)
        q = arc / math.pi * 58 * (1 + .012 * np.sin(yy * .5)) + .10 * np.sin(yy * .9 + arc * 5)
        S.paint_attr(self.body, "pleat", (1 - np.abs(np.sin(math.pi * q))) ** 2.2 * low * sm(yy, -2.6, .2) * sm(-yy, -H + .35, -H + 1.4))
        S.paint_attr(self.body, "shade", np.maximum(np.exp(-((z - jl) / .040) ** 2) * hd * (np.abs(x) > .2), np.exp(-((np.abs(x) - .13) / .05) ** 2 - ((yy - 10.05) / .28) ** 2) * (z > .4)))
        self.eyes = []
        eye = S.simple("bw_eye", (.004, .004, .005), .08, .7)
        for s in (-1, 1):
            c = V3((S.on_skin(self.body, s, 9.35, -.56) - s * .02, 9.35, -.56))
            o = G.ball(c, (.075, .095, .080), 28)
            o.data.materials.append(eye)
            o.parent = self.root
            self.eyes.append(o)
            for u in (-1, 1):
                Q = [(c.x + s * .06 * math.sin(math.pi * k / 14), c.y + .17 * math.cos(math.pi * k / 14), c.z + u * .078 * math.sin(math.pi * k / 14)) for k in range(15)]
                o = B.tube("lid", Q, [.006 + .012 * math.sin(math.pi * k / 14) for k in range(15)], m, self.root)
                self._attrs(o)
                self.eyes.append(o)
        # 胸鰭：細長、尖
        self.fl = []
        for s in (-1, 1):
            X = 1.62
            st = [((s * (X - .45), 8.05, -.92), (s * (X - .45), 5.90, -.98), 1.0), ((s * (X + .25), 7.72, -1.05), (s * (X + .15), 6.02, -1.10), .80), ((s * (X + 1.1), 7.05, -1.25), (s * (X + .85), 5.62, -1.28), .52),
                  ((s * (X + 2.1), 5.95, -1.45), (s * (X + 1.75), 4.85, -1.46), .32), ((s * (X + 3.1), 4.45, -1.58), (s * (X + 2.80), 3.72, -1.58), .16), ((s * (X + 3.75), 3.20, -1.62), (s * (X + 3.60), 2.95, -1.62), .05)]
            o = S.foil("flipper", st, m, self.root, 48, 14)
            self._attrs(o)
            W = co(o)
            C.blend_root(o, self.body, 1 - sm(W[:, 0] * s, X + .25, X + .75))
            self.fl.append((s, o, W, X))
        # 背鰭：小小一片
        st = [((0, -7.75, .95), (0, -9.05, .95), .34), ((0, -8.15, 1.28), (0, -9.02, 1.26), .22), ((0, -8.62, 1.56), (0, -9.10, 1.50), .10), ((0, -8.98, 1.70), (0, -9.16, 1.66), .02)]
        d = S.foil("dorsal", st, m, self.root, 40, 10)
        self._attrs(d)
        C.blend_root(d, self.body, 1 - sm(co(d)[:, 2], 1.22, 1.44))
        # 尾鰭
        half = [(0, 1.05, -.42, .52), (.45, .98, -.62, .54), (1.05, .70, -.82, .46), (1.9, .18, -.98, .34), (2.8, -.42, -1.22, .21), (3.55, -.98, -1.48, .11), (4.02, -1.42, -1.66, .05), (4.28, -1.62, -1.72, .012)]
        oy = -H + .42
        st = [((q * a, le + oy, 0), (q * a, te + oy, 0), h) for q, K in ((-1, half[:0:-1]), (1, half)) for a, le, te, h in K]
        f = self.fluke = S.foil("fluke", st, m, self.root, 60, 16)
        self._attrs(f)
        W = co(f)
        C.blend_root(f, self.body, np.array(C.near_weight(f, self.body, .02, .30)) * sm(W[:, 1], oy + .3, oy + .9))
        self.b = S.Bender([self.body, d, f, *self.eyes, *[q[1] for q in self.fl]], -1.0, -H, 21)
        self._water()
        self.update(0)

    def _attrs(self, o):
        V = co(o)
        S.paint_attr(o, "pale", .25 * sm(S.fbm(V, 1.1, 5), -.2, .6))
        for n in ("shade", "pleat", "scar"):
            S.paint_attr(o, n, np.zeros(len(V)))

    # ---- 沿身體往下流、從下巴和鰭尖滴下來的水
    def _water(self):
        k = Nodes("bw_drop")
        k.b.inputs["Base Color"].default_value = (.80, .90, .95, 1)
        k.b.inputs["Roughness"].default_value, k.b.inputs["Alpha"].default_value = .06, .62
        k.b.inputs["Emission Color"].default_value, k.b.inputs["Emission Strength"].default_value = (.75, .86, .95, 1), .25
        k.m.surface_render_method = "BLENDED"
        rng = np.random.default_rng(12)
        n = self.nd = 15000
        self.dph, self.dT, self.ds = rng.random(n), rng.uniform(1.1, 2.1, n), .0045 + .017 * rng.random(n) ** 4
        src = rng.random(n)
        V = co(self.body)
        side = V[(np.abs(V[:, 0]) > 1.2) & (V[:, 1] > -3) & (V[:, 1] < 13)]
        chin = V[(V[:, 1] > 12.5) & (V[:, 2] < -.35)]
        fl = [W[W[:, 1] < np.interp(np.abs(W[:, 0]), [1.6, 4.9], [6.3, 3.9])] for _, _, W, _ in self.fl]
        st = rng.integers(0, 90, n)                                         # 水匯成一股一股，不是平均的雨
        P = np.where((src < .22)[:, None], side[rng.integers(len(side), size=90)][st], chin[rng.integers(len(chin), size=90)][st])
        for j in (0, 1):
            m = (src > .50 + .25 * j) & (src <= .75 + .25 * j)
            P[m] = fl[j][rng.integers(len(fl[j]), size=26)][st[m] % 26]
        self.dp = P                                                          # 局部座標的出發點（隨身體晃的量很小，用靜止位置）
        self.dv = rng.normal(0, .17, (n, 2)) + np.sign(P[:, [0, 2]]) * (.15 + .55 * rng.random((90, 2))[st])
        self.nc = 4200                                                       # 最後 4,200 顆：尾巴四周濺起的水冠
        q = rng.uniform(0, TAU, n)
        self.ring = np.stack([np.cos(q), np.sin(q)], 1)
        self.rv, self.rz = rng.uniform(.6, 2.6, n), rng.uniform(2.2, 6.4, n) * rng.random(n) ** .5
        F = []
        for i in range(n):
            a = i * 6
            F += [(a, a + 1, a + 2), (a, a + 2, a + 3), (a, a + 3, a + 4), (a, a + 4, a + 1), (a + 5, a + 2, a + 1), (a + 5, a + 3, a + 2), (a + 5, a + 4, a + 3), (a + 5, a + 1, a + 4)]
        self.drops = obj("drops", np.zeros((n * 6, 3)), F, k.m)
        self.drops.visible_shadow = False
        # 皮膚表面往下跑的水膜：一條條細流
        self.sheet = None

    def _drops(self, t):
        u = (t / self.dT + self.dph) % 1
        q = u * self.dT
        s = self.ds * np.minimum(1, u * 8)
        P = self.dp.copy()
        T = np.linspace(t - 2.2, t, 23)                                      # 出發那一刻的身體位置（23 個時間點內插）
        O_ = np.stack([np.stack(self.spine(a, self.dp[:, 1]), 1) for a in T])
        f = np.clip((t - q - T[0]) / (T[1] - T[0]), 0, 21.999)
        k0 = f.astype(int)
        n_ = np.arange(self.nd)
        o_ = O_[k0, n_] * (1 - f % 1)[:, None] + O_[k0 + 1, n_] * (f % 1)[:, None]
        P[:, 0], P[:, 2], P[:, 1] = P[:, 0] + o_[:, 0], P[:, 2] + o_[:, 1], P[:, 1] + o_[:, 2]
        W = np.stack([P[:, 0] + self.dv[:, 0] * q, -P[:, 2] - self.dv[:, 1] * q, P[:, 1] + H - 4.9 * q * q], 1)      # 局部 z→世界 −y
        W[:, 0], W[:, 1] = W[:, 0] - self.tail[0], W[:, 1] + self.tail[2]                    # 尾巴固定在原點時整隻被拉回來多少，水也要跟；漏掉就會懸在旁邊
        i = slice(self.nd - self.nc, None)
        W[i, :2] = self.ring[i] * (3.1 + self.rv[i] * q[i])[:, None]
        W[i, 2] = .25 + self.rz[i] * q[i] - 4.9 * q[i] ** 2
        c, z_ = math.cos(self.RZ), math.sin(self.RZ)
        W[:, 0], W[:, 1] = W[:, 0] * c - W[:, 1] * z_, W[:, 0] * z_ + W[:, 1] * c
        L = s * (1.4 + q * 7.)
        s = np.where(W[:, 2] < .1, 0, s)
        O = np.array([[0, 0, 1.6], [1, 0, 0], [0, 1, 0], [-1, 0, 0], [0, -1, 0], [0, 0, -1.]])
        V = W[:, None] + O[None] * np.stack([s, s, L], 1)[:, None]
        self.drops.data.vertices.foreach_set("co", V.astype("f").ravel())
        self.drops.data.update()

    # ---- 動作：像剛衝上來、停在最高點那樣慢慢擺；胸鰭張合、尾鰭撐著
    def _slopes(self, t):
        w = TAU * self.freq
        s1 = lambda d: .150 * np.sin(w * 2. * t - d * .115) * (.45 + .6 * sm(-d, -14, 14)) + .055 * np.exp(-((d + 11) / 5.5) ** 2) + .028 * np.exp(-((d - 12) / 4) ** 2)
        s2 = lambda d: .115 * np.sin(w * 1.4 * t - d * .10 + 1.1) + .012 * np.sin(w * 1.9 * t - d * .10)
        return s1, s2

    def spine(self, t, y):
        """身體中心線在 t 時的世界位移（相對靜止、尾巴固定）：水滴要從「落下那一刻身體在哪」出發。"""
        g = np.linspace(-H, H, 141)
        s1, s2 = self._slopes(t)
        d = -1.0 - g
        pit, yaw = s1(d), s2(d)
        ds = g[1] - g[0]
        x, z, a = np.cumsum(np.sin(yaw)) * ds, np.cumsum(-np.sin(pit)) * ds, np.cumsum(np.cos(pit) * np.cos(yaw)) * ds
        x, z, a = x - x[2], z - z[2], a - a[2] + g[2]
        return np.interp(y, g, x), np.interp(y, g, z), np.interp(y, g, a) - y

    def update(self, t):
        w = TAU * self.freq
        s1, s2 = self._slopes(t)
        flap = {s: .46 * math.sin(w * 1.9 * t + (0 if s > 0 else .7)) + .12 * math.sin(w * 3.8 * t + 1) + .30 for s in (-1, 1)}

        turn = -.95 + .30 * math.sin(w * 1.4 * t + .4)                           # 旋身：尾柄往後扭，尾鰭正面朝鏡頭，跟著身體晚半拍轉
        breath = .5 + .5 * math.sin(w * 2.4 * t)

        def extra(o, V):
            V = part(o, V)
            y = V[:, 1]
            a = turn * sm(-y, -3., 14.5) + .10 * math.sin(w * 1.4 * t + 1.5) * sm(y, 2, 15)
            r = V.copy()
            r[:, 0], r[:, 2] = V[:, 0] * np.cos(a) + V[:, 2] * np.sin(a), -V[:, 0] * np.sin(a) + V[:, 2] * np.cos(a)
            k = sm(y, 1.5, 7) * sm(-y, -15.5, -11) * sm(-V[:, 2], .4, 1.6)        # 喉囊像呼吸一樣鼓起、縮回
            r[:, 2] -= .30 * breath * k
            return r

        def part(o, V):
            for s, f, W, X in self.fl:
                if o is f:
                    g = np.maximum(0, W[:, 0] * s - (X - .1))                # 離肩多遠；鰭尖慢半拍、彎多一點
                    a = flap[s] * sm(g, 0, .9) + .26 * math.cos(w * 1.9 * t - .6) * (g / 3.3) ** 2
                    dx, dz = W[:, 0] - s * (X - .1), W[:, 2] + 1.0
                    r = W.copy()
                    r[:, 0] = s * (X - .1) + dx * np.cos(a) - s * dz * np.sin(a)
                    r[:, 2] = -1.0 + dz * np.cos(a) + s * dx * np.sin(a)
                    return r
            if o is self.fluke:
                if not hasattr(self, "mid"):
                    self.mid = np.flatnonzero(np.abs(V[:, 0]) < .3)                # 尾鰭正中間的點：照靜止形狀挑一次，之後都用同一批
                r = V.copy()
                k = (np.abs(V[:, 0]) / 4.1) ** 2
                r[:, 2] += (.45 * math.sin(w * 1.5 * t - 1.9) * k + .10 * k)
                return r
            return V
        self.b.apply(s1, extra, s2)
        # 尾巴固定在海面：把彎曲後的尾端拉回原點
        V = co(self.fluke)
        n = V[self.mid].mean(0)                                                   # 每格重新挑的話，扭過頭會挑不到點 → NaN，整隻消失、那一格卡 10 分鐘
        self.root.location = Matrix.Rotation(self.RZ, 3, "Z") @ V3((-n[0], n[2], H))
        self.tail = n
        self._drops(t)

    def check(self):
        def peak(h):
            P = []
            for i in range(int(h * 2.)):
                self.update(3 + i / h)
                P.append(np.concatenate([co(self.body)[::20011], co(self.fl[1][1])[-3:], co(self.fluke)[:3]]))
            return np.linalg.norm(np.diff(np.array(P), 2, axis=0), axis=2).max(0) * h * h
        a, b = peak(15), peak(30)
        self.update(3.)
        bpy.context.view_layer.update()
        z = [(self.body.matrix_world @ V3(c)).z for c in self.body.bound_box]
        print("TRIS CHECK 折點 %.2f｜吻端 %.2f m（紀錄 %.2f）｜皮 %d 點" % ((b / np.maximum(a, .5)).max(), max(z), LEN, len(self.body.data.vertices)))


# ---------------------------------------------------------------- 海面、浪花、小漁船
class Sea:
    def __init__(self, r0=5.2):
        k = Nodes("bw_sea")
        geo = k.N.new("ShaderNodeNewGeometry").outputs["Position"]
        n1, n2 = k.noise(geo, .9, 8, .62), k.noise(geo, 4.5, 5, .6)
        foam = k.math("MULTIPLY", k.attr("foam"), k.rng(n1, .38, .60), True)
        k.put(k.b.inputs["Base Color"], k.mix(foam, k.mix(k.attr("crest"), (.006, .030, .042), (.020, .105, .115)), (.80, .86, .88)))
        k.put(k.b.inputs["Roughness"], k.rng(foam, 0, 1, .15, .7))
        k.b.inputs["IOR"].default_value = 1.33
        k.put(k.b.inputs["Normal"], k.bump(n2, .22, .06, k.bump(n1, .35, .30)))
        n = self.n = 420
        g = np.sign(np.linspace(-1, 1, n)) * np.abs(np.linspace(-1, 1, n)) ** 2.6 * 900
        X, Y = np.meshgrid(g, g, indexing="ij")
        self.X, self.Y = X.ravel(), Y.ravel()
        i = np.arange(n - 1)
        a = (i[:, None] * n + i[None]).ravel()
        self.o = obj("sea", np.stack([self.X, self.Y, 0 * self.X], 1), np.stack([a, a + n, a + n + 1, a + 1], 1).tolist(), k.m)
        for nm in ("foam", "crest"):
            self.o.data.attributes.new(nm, "FLOAT", "POINT")
        rng = np.random.default_rng(6)
        self.w = [(TAU / L, rng.normal(.6, .6), A, rng.uniform(0, 6)) for L, A in ((46, .42), (29, .30), (17, .20), (11, .13), (7.3, .085), (4.7, .055), (3.1, .034))]
        self.r0 = r0

    def h(self, x, y, t):
        z, dx, dy = 0., 0., 0.
        for k, a, A, p in self.w:
            q = k * (x * math.cos(a) + y * math.sin(a)) - math.sqrt(9.8 * k) * t + p
            z = z + A * np.sin(q)
            dx, dy = dx + .75 * A * math.cos(a) * np.cos(q), dy + .75 * A * math.sin(a) * np.cos(q)
        return z, dx, dy

    def update(self, t):
        r = np.hypot(self.X, self.Y)
        z, dx, dy = self.h(self.X, self.Y, t)
        far = 1 - sm(r, 120, 420)
        near = np.exp(-((r - self.r0) / 3.2) ** 2)
        rip = .22 * np.sin(r * 1.55 - t * 4.6) * np.exp(-r / 11.) * sm(r, 1, 3)                 # 尾巴撐水的一圈圈
        z = z * far * (1 - .5 * near) + rip + .30 * near - 1.25 * np.exp(-(r / 3.6) ** 2)          # 尾巴下面的水被壓開
        self.o.data.vertices.foreach_set("co", np.stack([self.X + dx * far, self.Y + dy * far, z], 1).astype("f").ravel())
        a = self.o.data.attributes
        a["crest"].data.foreach_set("value", np.clip(.5 + z * .9, 0, 1).astype("f"))
        fo = 1.25 * np.exp(-((r - self.r0 - .6) / 3.4) ** 2) + .55 * np.exp(-r / 12.) * np.clip(np.sin(r * 1.55 - t * 4.6), 0, 1) + sm(z, .72, 1.15) * .6
        a["foam"].data.foreach_set("value", np.clip(fo, 0, 1).astype("f"))
        self.o.data.update()


def boat():
    """6 公尺的划槳漁船＋兩個人影大小的水手（尺）。"""
    e = B.empty("boat")
    hull, trim, wood = C.paint("boat_h", (.10, .20, .26), .45, scale=3), C.paint("boat_t", (.62, .58, .48), .5, scale=4), C.paint("boat_w", (.30, .18, .09), .6, scale=5)
    U, A = np.linspace(-1, 1, 41), np.linspace(-math.pi / 2, math.pi / 2, 21)
    V = []
    for u in U:
        w = 1.0 * (1 - abs(u) ** 2.6) ** .75 + .015
        for a in A:
            sh = .72 + .34 * u * u
            V.append((w * math.sin(a), 3. * u * (1 + .06 * abs(math.sin(a))), sh - (sh + .28 * (1 - u ** 4)) * math.cos(a) ** .75))
    F = [(i * 21 + j, i * 21 + j + 1, (i + 1) * 21 + j + 1, (i + 1) * 21 + j) for i in range(40) for j in range(20)]
    o = obj("hull", V, F, hull)
    o.parent = e
    md = o.modifiers.new("s", "SOLIDIFY")
    md.thickness = .05
    for j in (0, 20):
        B.tube("gun", [V[i * 21 + j] for i in range(41)], .045, trim, e)
    from craft_station import block
    for y in (-1.5, 0, 1.5):
        block((0, y, .42), (1.55, .28, .05), [wood], e, .01)
    coat, face, hat = C.paint("oil", (.70, .42, .05), .4, scale=6), flat("sk", (.45, .28, .20), .6, sss=.1), C.paint("hat", (.62, .36, .04), .4)
    for y, s in ((-1.5, 1), (1.5, -1)):
        for q, r, m in (((0, y, .78), (.24, .19, .36), coat), ((0, y + .02 * s, 1.27), (.105, .12, .14), face), ((0, y, 1.37), (.20, .22, .045), hat), ((0, y, 1.42), (.12, .13, .09), hat), ((.13, y + .28 * s, .52), (.10, .30, .10), coat), ((-.13, y + .28 * s, .52), (.10, .30, .10), coat)):
            b = G.ball(q, r, 20)
            b.data.materials.append(m)
            b.parent = e
        for x in (-1, 1):
            B.tube("arm", B.spline([(x * .22, y, 1.02), (x * .36, y + .20 * s, .80), (x * .25, y + .46 * s, .86)], 14), [.085 - .03 * i / 13 for i in range(14)], coat, e)
    for x in (-1, 1):
        B.tube("oar", [(x * .25, 1.05, .87), (x * 2.7, .75, -.12)], .032, wood, e)
    return e


def harbour():
    sc = bpy.context.scene
    G.savanna(sun=(.90, -.10, .46), col=(1, .86, .68), energy=5.6)
    bpy.data.objects.remove(next(o for o in sc.objects if o.name.startswith("ground")))
    cr = next(n for n in sc.world.node_tree.nodes if n.type == "VALTORGB").color_ramp
    for e, c in zip(cr.elements, ((.70, .70, .68), (.50, .60, .68), (.22, .36, .54), (.055, .13, .29))):
        e.color = (*c, 1)
    sea, bt = Sea(), boat()

    def step(t):
        sea.update(t)
        x, y = 11.5, 3.2
        z = [float(sea.h(np.array(a), np.array(b), t)[0]) for a, b in ((x, y), (x + 1, y), (x, y + 2.5), (x, y - 2.5))]
        bt.matrix_basis = Matrix.Translation((x, y, z[0] * .8 - .05)) @ Matrix.Rotation(1.1, 4, "Z") @ Matrix.Rotation((z[2] - z[3]) / 5, 4, "X") @ Matrix.Rotation(-(z[1] - z[0]) * .6, 4, "Y")
    return step


G.SCENE["BlueWhale"] = harbour
G.VIEWS["BlueWhale"] = [((38, 34, 3.4), (-1.5, 0, 15.2), 28), ((13.5, 10.5, 27.2), (0, .2, 26.6), 40), ((17, 13.5, 22), (.3, .5, 20.5), 32), ((17.5, 17., 2.6), (4.6, 1, 3.6), 30)]
G.MVIEW["BlueWhale"] = ((39, 31, 3.6), (-1.5, 0, 15.1), 28)

if __name__ == "__main__" and "--" in sys.argv:
    av = sys.argv[sys.argv.index("--") + 1:]
    G._demo(av[0], os.path.abspath(av[1]), av[2] if len(av) > 2 else "still", int(av[3]) if len(av) > 3 else 960, BlueWhale)
