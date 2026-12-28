"""「巨人有多高」：自由女神，地面到火炬尖 92.99 m（2026-12-28）。
    import craft_liberty as S; a = S.Liberty(); a.update(t)      # 臉朝 +Y、地面 z=0、公尺
試片：blender -b --factory-startup -noaudio -P craft_liberty.py -- Liberty 輸出資料夾 [check|still|motion] [寬]

尺寸（美國國家公園署 Statue Statistics）：地面到基座頂 46.94 m、腳跟到火炬 46.05 m、腳跟到頭頂 33.86 m、石板 7.19×4.14×0.61 m、頭 5.26 m。
雕像用「1.8 高的人」的座標做，再放大 18.81 倍。衣服兩層：裡面的長袍是垂墜褶，外面的披布從左肩這個張力點斜斜放射到右髖。
"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _craft as C  # noqa: E402
import craft_burj as K  # noqa: E402
import craft_giants as G  # noqa: E402
import craft_micro as M  # noqa: E402
import craft_people as P  # noqa: E402

TAU, V3, ss, nss, flesh, obj, ball = C.TAU, Vector, G.ss, G.nss, G.flesh, G.obj, G.ball
S_, BASE = 33.86 / 1.80, 46.94
ENV = [(0, .272, .250, .0), (.3, .262, .225, .0), (.6, .262, .210, .0), (.9, .262, .200, .0), (1.05, .248, .186, 0), (1.25, .232, .160, 0), (1.38, .222, .135, -.004), (1.45, .190, .108, -.010), (1.50, .125, .082, -.016), (1.54, .072, .070, -.018), (1.58, .062, .064, -.018)]


def copper(name="m_copper", seams=True):
    k = G.Nodes(name)
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    big, run, fine = k.noise(oc, 3.2, 6, .6), k.noise(oc, 15, 7, .66, (1, 1, .09)), k.noise(oc, 70, 5, .6)
    c = k.mix(k.rng(big, .32, .68), (.125, .300, .245), (.235, .455, .375))
    c = k.mix(k.rng(run, .50, .72, 0, .92 if seams else .22), c, (.060, .075, .055))                                 # 雨水往下流的深色條
    c = k.mix(k.rng(run, .28, .42, .62, 0), c, (.50, .68, .60))
    c = k.mix(k.math("MULTIPLY", k.attr("crease"), .90), c, (.050, .046, .032))
    h = fine
    if seams:                                                                                     # 銅皮一片一片：細縫
        uv = k.attr("cloth", "Vector")
        br = k.N.new("ShaderNodeTexBrick")
        br.inputs["Scale"].default_value, br.inputs["Mortar Size"].default_value, br.inputs["Mortar Smooth"].default_value = 5.2, .0035, .6
        for n_, v in (("Color1", .35), ("Color2", .75), ("Mortar", 0.)):
            br.inputs[n_].default_value = (v, v, v, 1)
        mp = k.N.new("ShaderNodeMapping")
        mp.inputs["Rotation"].default_value = (0, 0, math.pi / 2)
        k.L.new(uv, mp.inputs[0])
        k.L.new(mp.outputs[0], br.inputs["Vector"])
        c = k.mix(k.math("MULTIPLY", k.math("MULTIPLY", br.outputs["Fac"], k.rng(big, .35, .65)), .34), k.mix(k.rng(br.outputs[0], .3, .8, 0, .16), c, (.30, .50, .42)), (.040, .075, .062))
        h = k.math("SUBTRACT", fine, k.math("MULTIPLY", br.outputs["Fac"], .5))
    k.put(k.b.inputs["Base Color"], c)
    k.b.inputs["Metallic"].default_value = .12
    k.put(k.b.inputs["Roughness"], k.rng(fine, .3, .7, .50, .72))
    k.put(k.b.inputs["Normal"], k.bump(h, .22, .0025, k.bump(big, .2, .006)))
    return k.m


def stone(name, col, s=1., course=1.2):
    """花崗岩：一層層的石塊縫、風化斑、往下的水痕。"""
    k = G.Nodes(name)
    ge = k.N.new("ShaderNodeNewGeometry")
    p, n = k.N.new("ShaderNodeSeparateXYZ"), k.N.new("ShaderNodeSeparateXYZ")
    k.L.new(k.N.new("ShaderNodeTexCoord").outputs["Object"], p.inputs[0])
    k.L.new(ge.outputs["Normal"], n.inputs[0])
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    u = k.math("ADD", k.math("MULTIPLY", p.outputs[0], k.math("ABSOLUTE", n.outputs[1])), k.math("MULTIPLY", p.outputs[1], k.math("ABSOLUTE", n.outputs[0])))
    cb = k.N.new("ShaderNodeCombineXYZ")
    k.L.new(u, cb.inputs[0])
    k.L.new(p.outputs[2], cb.inputs[1])
    br = k.N.new("ShaderNodeTexBrick")
    br.inputs["Scale"].default_value, br.inputs["Brick Width"].default_value, br.inputs["Row Height"].default_value, br.inputs["Mortar Size"].default_value = 1., course * 2.1, course, .035
    for n_, v in (("Color1", .2), ("Color2", .8), ("Mortar", 0.)):
        br.inputs[n_].default_value = (v, v, v, 1)
    k.L.new(cb.outputs[0], br.inputs["Vector"])
    a, b = k.noise(oc, .35 * s, 6), k.noise(oc, 2.2 * s, 7, .65, (1, 1, .12))
    c = k.mix(k.rng(br.outputs[0], .2, .8), tuple(x * .82 for x in col), tuple(min(1, x * 1.12) for x in col))
    c = k.mix(k.rng(b, .48, .72, 0, .6), c, tuple(x * .42 for x in col))
    c = k.mix(k.rng(a, .5, .7, 0, .3), c, tuple(x * .6 for x in col))
    side = k.rng(k.math("ABSOLUTE", n.outputs[2]), .5, .7, 1, 0)
    mo = k.math("MULTIPLY", br.outputs["Fac"], side)
    k.put(k.b.inputs["Base Color"], k.mix(k.math("MULTIPLY", mo, .7), c, tuple(x * .30 for x in col)))
    k.b.inputs["Roughness"].default_value = .85
    k.put(k.b.inputs["Normal"], k.bump(k.math("SUBTRACT", k.noise(oc, 6 * s, 5), k.math("MULTIPLY", mo, 1.5)), .5, .06))
    return k


class Boxes(K.Shell):
    def b(self, x, y, z0, z1, wx, wy, top=1.):
        V = [(x + sx * wx * f, y + sy * wy * f, z) for z, f in ((z0, 1.), (z1, top)) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        self.add(V, [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)])

    def four(self, x, y, z0, z1, wx, wy, top=1.):
        """同一塊放在四個面。"""
        for q in range(4):
            c, s = round(math.cos(q * TAU / 4)), round(math.sin(q * TAU / 4))
            w = (wx, wy) if q % 2 == 0 else (wy, wx)
            self.b(c * x - s * y, s * x + c * y, z0, z1, *w, top)

    def bevel(self, name, mat, parent, w):
        o = self.make(name, mat, parent)
        return C.finish(o, w)


class Liberty:
    speed, near, clip, t0, dt, tstill = 0., .5, 9000, 2., .65, 3.

    def __init__(self, parent=None):
        e = self.root = P.empty("liberty", parent)
        h = self.fig = P.empty("figure", e, (0, 0, BASE))
        h.scale = (S_,) * 3
        self.cu, self.cu2 = copper(), copper("m_copper_skin", False)
        for n in self.cu2.node_tree.nodes:                                                        # 臉和手的水痕淡一點，不然像淚痕
            if n.type == "MAP_RANGE" and abs(n.inputs["To Max"].default_value - .75) < 1e-4:
                n.inputs["To Max"].default_value = .0
        self.gold = C.paint("m_gilt", (.95, .60, .16), .20, 1., scale=20, grime=.12, micro=.05)
        self.robe()
        self.arms()
        self.head()
        self.pedestal()

    # ---------------- 衣服
    def env(self, z):
        zt, w, d, c = (np.array(v) for v in zip(*ENV))
        return np.interp(z, zt, w), np.interp(z, zt, d), np.interp(z, zt, c)

    def surf(self, a, z, r):
        """身體外形往外 r 的點；右膝往前頂。a＝0 正前方、+90° 是她的右手邊（+X）。"""
        w, d, c = self.env(z)
        ex = 2.3
        s, k = np.sin(a), np.cos(a)
        x, y = np.sign(s) * np.abs(s) ** (2 / ex) * (w + r), np.sign(k) * np.abs(k) ** (2 / ex) * (d + r) + c
        kn = np.exp(-((z - .50) / .17) ** 2 - ((x - .095) / .085) ** 2) * nss(k, 0, .5)
        sh = np.exp(-((x - .105) / .085) ** 2) * nss(z, .50, .10) * nss(k, 0, .5)
        br = .036 * (np.exp(-((z - 1.255) / .060) ** 2 - ((x - .075) / .055) ** 2) + np.exp(-((z - 1.255) / .060) ** 2 - ((x + .075) / .055) ** 2)) * nss(k, 0, .5)
        return np.stack([x, y + .085 * kn + .030 * sh + br, z], -1)

    def robe(self):
        # 裡層長袍：從腰的張力點往下的垂墜褶
        L = M.Loft("stola", 230, 520, self.cu, self.fig, L=1.6, W=1.6, thick=.006)
        z = 1.565 - 1.545 * L.u
        a = (L.v - .5) * TAU
        u = np.clip((1.10 - z) / 1.08, 0, 1.2)
        f = C.drop_folds(L.v, u, 30, 3)
        flat = np.exp(-((z - .50) / .15) ** 2 - ((a - .42) / .30) ** 2)                             # 膝蓋把布繃平
        amp = (.010 + .046 * nss(u, 0, .9)) * (1 - .85 * flat)
        f2 = C.drop_folds(L.v, np.clip((1.52 - z) / .42, 0, 1), 22, 8)
        up = nss(z, 1.06, 1.16)
        n = C.vnoise(np.stack([np.sin(a) * 2, np.cos(a) * 2, z * 3], -1), 3., 3, seed=2) - .5
        chest = C.drop_folds(L.v, np.clip((1.50 - z) / .40, 0, 1.2), 34, 12, width=1.1, late=.2)
        vee = np.abs(np.sin((np.abs(a) * .9 + (z - 1.2) * 4.2) * 9)) ** .8 * nss(np.cos(a), .2, .7) * nss(z, 1.26, 1.36)
        f2 = np.maximum(chest, vee * .9)
        d = (f * amp) * (1 - up) + f2 * .026 * up + n * .008
        hem = .018 * np.sin(a * 9) * nss(u, .9, 1.05)
        Q = self.surf(a, z + hem, d - .010)
        L.set(Q, (1 - f) * (1 - up) * nss(u, .05, .3) * .9 + (1 - f2) * .5 * up)
        # 外層披布：左肩放射到右髖，右髖以下再垂墜
        L = M.Loft("palla", 230, 620, self.cu, self.fig, L=1.3, W=1.6, thick=.010)
        a = (L.v - .5) * TAU
        s = np.sin(a)
        top = 1.300 - .215 * np.tanh(1.7 * s) / np.tanh(1.7) + .045 * np.exp(-((a + 1.35) / .35) ** 2)
        hem = .40 + .20 * np.sin(a + .5) + .035 * np.sin(a * 3 + 1)
        zig = (np.abs(((L.v * 17 + .55 * np.sin(a * 2) + .35 * np.sin(a * 5 + 1)) % 1) - .5) - .25) * (.55 + .65 * C.vnoise(np.stack([np.sin(a) * 3, np.cos(a) * 3, 0 * a], -1), 1., 2, seed=7))                              # 下緣一段一段的 Z 字摺
        hem = hem + .075 * zig
        z = top + (hem - top) * L.u ** 1.02
        aw = np.where(a > 2.2, a - TAU, a)
        A = (-1.05, 1.46)                                                                          # 張力點：左肩
        dx, dz = (aw - A[0]) * .235, A[1] - z
        phi, R = np.arctan2(dz, dx) / math.pi, np.hypot(dx, dz)
        fan = C.drop_folds(phi, np.clip(R / 1.05, 0, 1.2), 26, 5, width=1.2, closed=False, late=.25)
        ver = C.drop_folds(L.v, np.clip((top - z) / .8, 0, 1.2), 24, 9)
        B = (1.45, 1.03)                                                                           # 第二個張力點：右髖收攏
        sw = np.clip((aw - A[0]) / (B[0] - A[0]), 0, 1)
        line = A[1] + (B[1] - A[1]) * sw
        swag = C.swag_folds(sw, np.clip((line - z) / .44, 0, 2), 5, 3)
        fw = nss(np.cos(a), -.35, .30)                                                              # 正面用斜褶，背後用直褶
        dp = nss(line - z, .34, .50)
        front = swag * (1 - dp) * .85 + fan * dp
        d = (front * fw + ver * (1 - fw))
        flat = np.exp(-((z - .52) / .13) ** 2 - ((aw - .42) / .26) ** 2)
        roll = np.exp(-(L.u / .030) ** 2)                                                           # 上緣捲起的厚邊
        amp = (.020 + .034 * nss(L.u, .05, .8)) * (1 - .8 * flat)
        n = C.vnoise(np.stack([s * 2, np.cos(a) * 2, z * 3], -1), 4., 3, seed=5) - .5
        Q = self.surf(a, z, .020 + d * amp + .024 * roll + n * .007 + .012 * nss(L.u, .93, 1.))
        L.set(Q, (1 - d) * nss(L.u, .02, .12) * .95)
        # 左肩往背後垂的披布尾
        L = M.Loft("tail", 150, 90, self.cu, self.fig, False, L=1., W=.5, thick=.010)
        v = L.v * 2 - 1
        f = C.drop_folds(L.v, L.u, 7, 4, closed=False)
        z = 1.505 - 1.02 * L.u
        Q = self.surf(-1.95 + v * (.34 + .20 * L.u), z + .03 * np.sin(v * 9) * L.u ** 3, .052 + .035 * f)
        L.set(Q, 1 - f)

    def tube(self, A, B, D, r, folds, n=110, m=96, seed=1, round_=.16, amp=.016, name="sleeve", und=0.):
        """袖子：沿手臂路徑的布，內側往下垂 und。"""
        L = M.Loft(name, n, m, self.cu, self.fig, L=.7, W=.5, thick=.007)
        p, T, q = M.path(A, B, D, n, round_)
        u = q / q[-1]
        X = np.array([0., 1, 0]) - T * T[:, 1:2]
        X /= np.linalg.norm(X, axis=1)[:, None]
        Y = np.cross(T, X)
        a = L.v * TAU
        f = C.drop_folds(L.v + .10 * np.sin(L.u * 4), L.u, folds, seed, late=.5)
        nz = C.vnoise(np.stack([np.cos(a) * 1.5, np.sin(a) * 1.5, L.u * 4], -1), 1., 3, seed=seed)
        zz = np.abs(((a / TAU * 2 + .1 * seed) % 1) * 2 - 1)                                      # Z 字：兩個來回
        ring = np.abs(np.sin(L.u * 13 + zz * 4.6 + 3.2 * nz)) ** .75 * np.clip(nz * 2.2 - .35, .15, 1)
        d = amp * (f * .55 + ring * 1.05) * (1 - .8 * nss(L.u, .80, .97))
        rr = np.interp(u, np.linspace(0, 1, len(r)), r)[:, None] + d
        O = p[:, None] + X[:, None] * (np.cos(a) * rr)[..., None] + Y[:, None] * (np.sin(a) * rr)[..., None]
        dn = nss(-(Y[:, None, 2] * np.sin(a) + X[:, None, 2] * np.cos(a)), .1, .9)
        O[..., 2] -= und * dn * np.sin(np.pi * np.clip(L.u * 1.05, 0, 1)) ** 1.2
        L.set(O, (1 - f) * .6 + (1 - ring) * .4)
        return p, T

    def arms(self):
        # 右臂高舉：肩 → 肘 → 腕，火炬在 2.10–2.45
        A, B, D = V3((.150, -.010, 1.395)), V3((.262, .020, 1.700)), V3((.315, .045, 2.030))
        self.tube(A - V3((.045, 0, .16)), A + V3((.030, .005, .06)), B - (B - A) * .06, [.120, .122, .108, .092, .080, .072], 9, seed=4, amp=.024, und=.085)
        fore = flesh([A, A.lerp(B, .5), B, B.lerp(D, .25), B.lerp(D, .6), D, D + V3((.004, .003, .03))], [.060, .066, .052, .061, .045, .031, .032], [.062, .070, .057, .062, .044, .028, .030], 40)
        P.give(fore, self.cu2, self.fig)
        # 火炬
        t0 = D + V3((-.012, .040, .060))
        ax = (V3((.330, .070, 2.448)) - V3((.312, .066, 2.02)))
        self.torch(V3((.316, .078, 2.0)), ax)
        h = P.hand(1, self.cu2, self.fig, (1.25, 1.35, .75), .5, .030)
        z = -(V3((.02, .10, 1))).normalized()                                                      # 手指方向＝−Z 局部 → 往上
        xh = V3((1, -.10, 0)).normalized()
        yh = (-z).cross(xh).normalized()
        xh = yh.cross(-z).normalized()
        # 拳頭繞著火炬柄：手腕在下、手指橫握
        R = Matrix((xh, yh, -z)).transposed()
        R = R @ Matrix.Rotation(math.radians(90), 3, "X") @ Matrix.Rotation(math.radians(-12), 3, "Z")
        h.matrix_basis = Matrix.Translation(V3((.336, .012, 2.075))) @ R.to_4x4() @ Matrix.Scale(1.06, 4)
        palm = flesh([D, D + V3((.012, -.012, .025)), V3((.336, .008, 2.078))], [.034, .035, .030], [.031, .034, .034], 28)
        P.give(palm, self.cu2, self.fig)
        # 左臂抱石板
        A, B, D = V3((-.165, -.012, 1.395)), V3((-.290, .030, 1.130)), V3((-.215, .235, 1.055))
        self.tube(A + V3((.03, 0, .035)), B, B.lerp(D, .72), [.088, .098, .100, .096, .104, .118], 12, seed=6, amp=.020, und=.13)
        P.give(flesh([B, B.lerp(D, .5), D], [.050, .044, .032], [.050, .042, .029], 32), self.cu2, self.fig)
        h = P.hand(-1, self.cu2, self.fig, (.30, .35, .25), .8, .012)
        d = (D - B).normalized()
        z = -d
        yh = (V3((0, .1, 1)) - z * V3((0, .1, 1)).dot(z)).normalized()
        xh = yh.cross(z)
        h.matrix_basis = Matrix.Translation(D) @ Matrix((xh, yh, z)).transposed().to_4x4()
        self.tablet()

    def torch(self, o, ax):
        e = P.empty("torch", self.fig, o)
        e.rotation_euler = V3(ax).to_track_quat("Z", "Y").to_euler()
        def lathe(prof, seg, mat, wav=0, n=0):
            V = [(r * (1 + wav * math.cos(n * TAU * k / seg)) * math.cos(TAU * k / seg), r * (1 + wav * math.cos(n * TAU * k / seg)) * math.sin(TAU * k / seg), z) for r, z in prof for k in range(seg)]
            F = [(i * seg + k, i * seg + (k + 1) % seg, (i + 1) * seg + (k + 1) % seg, (i + 1) * seg + k) for i in range(len(prof) - 1) for k in range(seg)] + [tuple(range(seg))[::-1], tuple(range((len(prof) - 1) * seg, len(prof) * seg))]
            o_ = P.give(obj("lathe", V, F), mat, e)
            return C.finish(o_, .0012, None, 2, 35)
        lathe([(.004, -.085), (.012, -.080), (.017, -.066), (.012, -.052), (.022, -.040), (.024, .02), (.026, .11), (.030, .135), (.024, .145), (.034, .165), (.050, .180), (.052, .186)], 48, self.cu2, .05, 12)
        lathe([(.050, .184), (.094, .192), (.098, .196), (.098, .203), (.090, .205), (.03, .205)], 64, self.cu2)
        V = []
        rail = []
        for i in range(48):                                                                        # 欄杆
            a = TAU * i / 48
            rail.append(flesh([(.094 * math.cos(a), .094 * math.sin(a), .203), (.095 * math.cos(a), .095 * math.sin(a), .232)], [.0011] * 2, [.0011] * 2, 6, 1))
        for z in (.219, .233):
            rail.append(flesh([(.095 * math.cos(a), .095 * math.sin(a), z) for a in np.linspace(0, TAU, 49)], [.0016] * 49, [.0016] * 49, 6, 1))
        P.give(P.join(rail), self.cu2, e)
        lathe([(.034, .204), (.034, .222), (.040, .226), (.048, .238), (.050, .246), (.040, .247)], 48, self.cu2, .04, 16)
        n, m = 60, 96                                                                              # 鍍金火焰：一片片往上捲
        V = []
        for i in range(n):
            u = i / (n - 1)
            for j in range(m):
                a = TAU * j / m
                tw = a + 1.5 * u
                r = .050 * (math.sin(math.pi * min(1, u * .93 + .10)) ** .75) * (1 - .25 * u) + .0008
                r *= 1 + .26 * u ** .5 * abs(math.sin(3.5 * tw)) ** .8 - .10 * u + .08 * math.sin(7 * tw + 4 * u) * u
                V.append((r * math.cos(a) + .010 * math.sin(3 * u) * u, r * math.sin(a), .244 + .207 * u))
        self.flame = P.give(obj("flame", V, [(i * m + j, i * m + (j + 1) % m, (i + 1) * m + (j + 1) % m, (i + 1) * m + j) for i in range(n - 1) for j in range(m)] + [tuple(range((n - 1) * m, n * m))]), self.gold, e)

    def tablet(self):
        e = P.empty("tablet", self.fig, (-.272, .238, 1.225))
        e.rotation_euler = (math.radians(12), math.radians(-9), math.radians(24))
        w, h, d = .110, .191, .0162
        o = P.give(obj("slab", [(x * w, y * d, z * h) for z in (-1, 1) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))], [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], None, False), self.cu2, e)
        C.finish(o, .003)
        fr = K.Shell()
        for x, z, a, b in ((0, h * .93, w * .93, .005), (0, -h * .93, w * .93, .005), (w * .90, 0, .005, h * .93), (-w * .90, 0, .005, h * .93)):
            fr.add([(x + sx * a, d + q, z + sz * b) for q in (-.002, .0045) for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))], [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)])
        C.finish(fr.make("frame", self.cu2, e), .0012)
        for s, z, k in (("JULY", .100, .042), ("IV", .045, .042), ("MDCC", -.020, .036), ("LXXVI", -.080, .034)):
            cu = bpy.data.curves.new("txt", "FONT")
            cu.body, cu.size, cu.extrude, cu.align_x, cu.bevel_depth = s, k, .003, "CENTER", .0006
            t = bpy.data.objects.new("txt", cu)
            bpy.context.scene.collection.objects.link(t)
            t.parent, t.location = e, (0, d + .002, z - k * .35)
            t.rotation_euler = (math.pi / 2, 0, math.pi)
            t.data.materials.append(self.cu2)

    def head(self):
        e = self.hd = P.empty("lib_head", self.fig, (0, -.006, 1.545))
        e.scale = (1.27,) * 3
        P.face("goddess", self.cu2, e, True, .0022)
        # 頭髮：中分，兩側波浪往後，腦後一個髻
        rng = np.random.default_rng(5)
        H = []
        for s in (-1, 1):
            for i in range(84):
                f = i / 83
                y0 = .070 - .130 * f + rng.normal(0, .002)
                z0 = .196 - .14 * max(0, (y0 - .02)) - .22 * max(0, -.02 - y0)
                Q = []
                for q in np.linspace(0, 1, 9):
                    th = q * (1.90 - .15 * f)
                    rx, rz = .083 + .017 * math.sin(min(1, q * 1.2) * 3), .090
                    wv = .0065 * math.sin(q * 15 + f * 5) * min(1, q * 4)
                    Q.append((s * (rx + wv) * math.sin(th), y0 - .060 * q ** 1.4 * (1 - .4 * f) + wv * 1.1, .110 + (z0 - .110) * math.cos(th) * (1 if math.cos(th) > 0 else .55) + .002))
                r = rng.uniform(.0046, .0070)
                H.append(flesh(Q, [r * .7] + [r] * 7 + [r * .5], [r * .8] + [r] * 7 + [r * .5], 7, 4))
            for j in range(9):                                                                    # 額前：從中分往兩鬢的大波浪，壓在冠的下緣
                y_, z_, o_ = .081 - .0045 * j, .1775 - .0035 * j, .0035 * (j % 3)
                H.append(flesh([(s * .003, y_ + .004, z_ + .004), (s * .026, y_ + .007 + o_, z_ - .003), (s * .050, y_ - .006 + o_, z_ - .016), (s * (.068 + o_), y_ - .030, z_ - .034), (s * (.080 + o_), y_ - .056, z_ - .052), (s * (.084 + o_), y_ - .080, z_ - .078)], [.0045, .0078, .0088, .0085, .0078, .0045], [.0045, .0070, .0080, .0080, .0070, .0045], 9, 5))
        for i in range(26):
            a = TAU * i / 26
            H.append(flesh([(.036 * math.cos(a + q * 2.4) * (1 - .75 * q), -.108 - .034 * math.sin(math.pi * min(1, q * .9)), .088 + .036 * math.sin(a + q * 2.4) * (1 - .75 * q)) for q in np.linspace(0, 1, 7)], [.0062] * 7, [.0062] * 7, 7, 3))
        for s in (-1, 1):
            for j in range(3):                                                                    # 頸後垂下的捲
                H.append(flesh([(s * (.030 + .012 * j) + .006 * math.sin(q * 14 + j), -.075 + .008 * math.cos(q * 14 + j) + .02 * q, .05 - .17 * q) for q in np.linspace(0, 1, 12)], [.0085 * (1 - .5 * q) for q in np.linspace(0, 1, 12)], [.0085 * (1 - .5 * q) for q in np.linspace(0, 1, 12)], 9, 3))
        P.give(P.join(H, "hair"), self.cu2, e)
        P.give(ball((0, -.016, .113), (.082, .094, .087), 36), self.cu2, e)
        # 冠：一圈帶窗的頭箍＋七道光芒
        n = 90
        A = np.linspace(-1.62, 1.62, n)
        def rim(z, r):
            z += .012
            return [(r * math.sin(a) * .98, r * math.cos(a) * 1.04 - .012, z - .020 * (1 - math.cos(a)) * .9) for a in A]
        prof = [(.152, .094), (.153, .100), (.160, .1005), (.162, .0985), (.186, .1040), (.188, .1075), (.196, .1080), (.200, .1045), (.200, .094)]
        V = [p for z, r in prof for p in rim(z, r)]
        F = [(i * n + j, i * n + j + 1, (i + 1) * n + j + 1, (i + 1) * n + j) for i in range(len(prof) - 1) for j in range(n - 1)]
        o = P.give(obj("diadem", V, F), self.cu2, e)
        md = o.modifiers.new("s", "SOLIDIFY")
        md.thickness = .003
        C.finish(o, .0008)
        dark = G.flat("m_win", (.012, .018, .020), .12, coat=.5)
        W, X = K.Shell(), K.Shell()
        for i in range(25):
            a = (i - 12) * .108
            c, nrm, tan = np.array([.1022 * math.sin(a) * .98, .1022 * math.cos(a) * 1.04 - .012]), np.array([math.sin(a), math.cos(a)]), np.array([math.cos(a), -math.sin(a)])
            z = .186 - .018 * (1 - math.cos(a))
            W.box(c, tan, nrm, .0040, .0012, z - .0085, z + .0085)
            for q in (-1, 1):
                X.box(c + tan * q * .0052, tan, nrm, .0010, .0030, z - .011, z + .011)
        W.make("windows", dark, e)
        X.make("mullions", self.cu2, e)
        for i in range(7):
            a = (i - 3) * .335
            d = V3((math.sin(a) * 1.0, .16 * math.cos(a), math.cos(a) * .92 + .10)).normalized()
            c = V3((.088 * math.sin(a), .040 * math.cos(a) + .030, .210 - .042 * (1 - math.cos(a))))
            L, w = .152, .0125
            sd = d.cross(V3((0, 1, 0))).normalized()
            up = sd.cross(d)
            V = []
            for u, k in ((0, 1.), (.25, .92), (1., .10)):
                V += [c + d * L * u + sd * w * k, c + d * L * u + up * w * .55 * k, c + d * L * u - sd * w * k, c + d * L * u - up * w * .55 * k]
            o = P.give(obj("ray", V, [(j * 4 + q, j * 4 + (q + 1) % 4, j * 4 + 4 + (q + 1) % 4, j * 4 + 4 + q) for j in range(2) for q in range(4)] + [(8, 9, 10, 11), (3, 2, 1, 0)], None, False), self.cu2, e)
            C.finish(o, .0012)
        e.rotation_euler = (-.05, 0, 0)

    # ---------------- 基座
    def pedestal(self):
        gran, conc = stone("m_granite", (.52, .44, .35), 1., .92), stone("m_concrete", (.46, .41, .34), .6, 1.5)
        dark = C.paint("m_dark", (.030, .028, .026), .8, scale=.4)
        B, D, R = Boxes(), Boxes(), Boxes()
        # 53 層以下：混凝土台基 → 粗石 → 門廊 → 盾牌帶 → 涼廊 → 簷口 → 頂
        B.b(0, 0, 19.8, 21.2, 10.6, 10.6)
        B.b(0, 0, 21.2, 22.0, 10.2, 10.2)
        for i in range(8):                                                                        # 粗石層：一層層縮
            w = 9.55 - .10 * i
            B.b(0, 0, 22.0 + i * .92, 22.0 + i * .92 + .86, w, w)
            B.b(0, 0, 22.0 + i * .92 + .80, 22.0 + (i + 1) * .92, w - .12, w - .12)
        B.b(0, 0, 29.36, 30.1, 9.2, 9.2)
        for j in range(5):                                                                        # 圓盾：四面各五個
            for q in range(4):
                a = q * TAU / 4
                x = (j - 2) * 3.2
                p = V3((x * math.cos(a) - 9.2 * math.sin(a), x * math.sin(a) + 9.2 * math.cos(a), 31.4))
                o = ball((0, 0, 0), (.95, .95, .30), 28)
                P.give(o, gran.m, self.root)
                o.location, o.rotation_euler = p, (math.pi / 2, 0, a + math.pi)
        B.b(0, 0, 30.1, 32.7, 8.95, 8.95)
        B.b(0, 0, 32.7, 33.3, 9.3, 9.3)
        w = 8.3
        D.b(0, 0, 33.3, 41.2, w - 2.0, w - 2.0)
        for s in (-1, 1):                                                                          # 四個厚角柱
            for q in (-1, 1):
                B.b(s * (w - 1.35), q * (w - 1.35), 33.3, 41.2, 1.35, 1.35, .97)
                for i in range(7):
                    B.b(s * (w - 1.35), q * (w - 1.35), 33.5 + i * 1.10, 34.35 + i * 1.10, 1.46 - .006 * i, 1.46 - .006 * i)
        B.b(0, 0, 41.2, 42.2, w + .1, w + .1)
        for j in range(4):                                                                         # 涼廊：每面四根方柱
            x = (j - 1.5) * 2.75
            B.four(x, w - .8, 33.3, 33.9, .62, .62)
            B.four(x, w - .8, 33.9, 40.4, .48, .48, .92)
            B.four(x, w - .8, 40.4, 41.2, .64, .64)
        R.four(0, w - .25, 34.35, 34.5, w - 2.7, .10)
        for j in range(37):
            R.four((j - 18) * .30, w - .25, 33.3, 34.35, .055, .055)
        for j in range(19):                                                                        # 簷口下的托座
            B.four((j - 9) * .92, w + .35, 42.2, 42.9, .24, .30)
        B.b(0, 0, 42.2, 42.9, w - .05, w - .05)
        B.b(0, 0, 42.9, 43.5, w + .75, w + .75)
        B.b(0, 0, 43.5, 43.8, w + .95, w + .95)
        for j in range(25):                                                                        # 觀景台矮牆
            B.four((j - 12) * .74, w + .72, 43.8, 44.75, .17, .12)
        B.four(0, w + .72, 44.75, 45.0, w + .92, .22)
        B.b(0, 0, 43.8, 45.6, 6.9, 6.9)
        B.b(0, 0, 45.6, 46.5, 6.4, 6.4)
        B.b(0, 0, 46.5, BASE, 5.6, 5.6)
        B.bevel("pedestal", gran.m, self.root, .07)
        D.make("shade", dark, self.root)
        R.make("balusters", gran.m, self.root)
        # 雕像腳下的銅底、腳、斷掉的腳鐐
        P.give(flesh([(0, 0, -.004), (0, 0, .012)], [.285, .28], [.26, .255], 64, 2), self.cu2, self.fig)
        for s, y, rz, h in ((-1, .255, -.10, 0), (1, .285, .16, .0)):
            f = flesh([(0, -.12, .035), (0, -.03, .045), (0, .05, .034), (0, .085, .022), (0, .10, .018)], [.034, .040, .046, .044, .030], [.034, .042, .030, .020, .014], 30)
            P.give(f, self.cu2, self.fig)
            f.location, f.rotation_euler = (s * .105, y, .012), (0, 0, rz)
            for j in range(5):
                t = flesh([(0, .0, 0), (0, .022, .002), (0, .040, -.004)], [.0105 - .001 * j] * 3, [.0100 - .001 * j] * 3, 12, 3)
                P.give(t, self.cu2, f)
                t.location = (-s * (.032 - .0165 * j), .088 - .005 * j * j * .5, .018)
        ch = []
        for i in range(9):
            c = V3((-.02 + .024 * i, .335 + .02 * math.sin(i * 1.3), .020))
            ch.append(flesh([c + (Matrix.Rotation(i * math.pi / 2, 3, "X") @ V3((.017 * math.cos(q), .010 * math.sin(q), 0))) for q in np.linspace(0, TAU, 13)], [.0036] * 13, [.0036] * 13, 8, 1))
        P.give(P.join(ch), self.cu2, self.fig)
        # 地基：方台收到 19.8；十一角星形堡
        F_ = Boxes()
        for i, (z0, z1, w0) in enumerate(((7.0, 9.2, 16.5), (9.2, 11.6, 15.2), (11.6, 14.2, 14.2), (14.2, 17.0, 13.2), (17.0, 19.8, 12.2))):
            F_.b(0, 0, z0, z1, w0, w0, .965)
            F_.b(0, 0, z1 - .35, z1, w0 + .05, w0 + .05)
        F_.bevel("foundation", conc.m, self.root, .10)
        star = [((63 if i % 2 == 0 else 44) * math.sin(TAU * i / 22), (55 if i % 2 == 0 else 39) * math.cos(TAU * i / 22)) for i in range(22)]
        fine = []
        for i in range(22):
            a, b = np.array(star[i]), np.array(star[(i + 1) % 22])
            fine += [a + (b - a) * f for f in np.linspace(0, 1, 9)[:-1]]
        n = len(fine)
        V, F = [], []
        for z, k in ((0, 1.03), (5.9, 1.), (5.95, 1.012), (6.7, 1.012), (6.75, 1.), (6.75, .955), (6.2, .95), (6.2, 0.02)):
            V += [(p[0] * k, p[1] * k, z) for p in fine]
        for i in range(7):
            F += [(i * n + j, (i + 1) * n + j, (i + 1) * n + (j + 1) % n, i * n + (j + 1) % n) for j in range(n)]
        o = P.give(obj("fort", V, F, None, False), stone("m_fort", (.36, .32, .27), .8, .8).m, self.root)

    def update(self, t):
        pass

    def check(self):
        bpy.context.view_layer.update()
        t = max((o.matrix_world @ v.co).z for o in [self.flame] for v in o.data.vertices)
        hd = max((o.matrix_world @ v.co).z for o in self.hd.children if o.name.startswith("part") for v in o.data.vertices)
        print("TRIS CHECK 火炬尖 %.2f（要 92.99）｜頭頂 %.2f（腳跟起 %.2f，要 33.86）｜面數 %d" % (t, hd, hd - BASE, sum(len(o.data.polygons) for o in bpy.data.objects if o.type == "MESH")))


# ---------------------------------------------------------------- 場景：自由島、紐約港、渡輪、海鷗
def tree(seed, h):
    r = np.random.default_rng(seed)
    if "p_leaf" not in bpy.data.materials:
        k = G.Nodes("p_leaf")
        k.put(k.b.inputs["Base Color"], k.mix(k.attr("tone"), (.030, .062, .016), (.115, .165, .042)))
        k.b.inputs["Roughness"].default_value = .55
        C.paint("p_bark", (.13, .10, .075), .9, scale=2)
    e = P.empty("tree")
    P.give(flesh([(0, 0, -.3), (.1, 0, h * .3), (0, .1, h * .6)], [h * .028, h * .022, h * .010], [h * .028, h * .022, h * .010], 10, 3), bpy.data.materials["p_bark"], e)
    cl = [np.array([r.normal(0, .17), r.normal(0, .17), r.uniform(.42, .86)]) * h for _ in range(17)]
    n = 5200
    c = np.array(cl)[r.integers(0, 17, n)]
    d = r.normal(0, 1, (n, 3))
    d /= np.linalg.norm(d, axis=1)[:, None]
    p = c + d * h * r.uniform(.10, .155, (n, 1))
    u = np.cross(d, r.normal(0, 1, (n, 3)))
    u /= np.linalg.norm(u, axis=1)[:, None]
    u = u + d * .35
    w = np.cross(u, d)
    s = h * .020
    V = np.stack([p - u * s, p + w * s * .6, p + u * s, p - w * s * .6], 1).reshape(-1, 3)
    o = P.give(obj("leaves", V, np.arange(4 * n).reshape(-1, 4).tolist(), None, False), bpy.data.materials["p_leaf"], e)
    P.attr(o, "tone", np.repeat(np.clip(.35 * r.random(n) + .65 * (p[:, 2] / h - .3), 0, 1), 4))
    return e


def harbor(a):
    import craft_titan as T
    import craft_tripod as TR
    sc = bpy.context.scene
    HZ = (.66, .66, .68)
    cr, sun = P.sky([(0., HZ), (.06, (.58, .62, .68)), (.20, (.22, .43, .74)), (.75, (.045, .15, .44))], (.74, .46, .34), 6.0, (1., .80, .56), .50, ((-.8, -.45, .35), 1.6, (.65, .78, 1.)))
    # 海
    k = G.Nodes("m_sea")
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    mv = k.N.new("ShaderNodeVectorMath")
    k.L.new(oc, mv.inputs[0])
    n1, n2, n3 = k.noise(mv.outputs[0], .035, 5, .55, (1, .45, 1)), k.noise(mv.outputs[0], .22, 5, .6, (1, .5, 1)), k.noise(oc, .004, 3)
    k.put(k.b.inputs["Base Color"], k.mix(k.rng(n3, .4, .6), (.010, .040, .050), (.018, .060, .068)))
    k.put(k.b.inputs["Roughness"], k.rng(n3, .4, .65, .10, .24))
    k.put(k.b.inputs["Normal"], k.bump(n2, .55, .45, k.bump(n1, .60, 2.2)))
    P.fogged(k, HZ, .00020)
    sfog = [n for n in k.N if n.type == "EMISSION"][-1]
    n, R = 80, 16000
    g = np.linspace(-1, 1, n + 1)
    g = np.sign(g) * np.abs(g) ** 2.2 * R
    obj("sea", [(x, y, -2.2) for x in g for y in g], [(i * (n + 1) + j, (i + 1) * (n + 1) + j, (i + 1) * (n + 1) + j + 1, i * (n + 1) + j + 1) for i in range(n) for j in range(n)], k.m)
    # 島：石堤、步道、草地
    q = np.linspace(0, TAU, 129)[:-1]
    isl = lambda f: [((128 + 10 * math.sin(2 * u)) * math.cos(u) * f, (108 + 6 * math.sin(3 * u)) * math.sin(u) * f - 8) for u in q]
    wall = stone("m_wall", (.33, .30, .26), .6, .7).m
    V = [(*c, z) for z, f in ((-3, 1.02), (.5, 1.), (.5, .985), (.02, .985)) for c in isl(f)]
    obj("bank", V, [(i * 128 + j, i * 128 + (j + 1) % 128, (i + 1) * 128 + (j + 1) % 128, (i + 1) * 128 + j) for i in range(3) for j in range(128)], wall, False)
    k = G.Nodes("m_lawn")
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    k.put(k.b.inputs["Base Color"], k.mix(k.rng(k.noise(oc, .05, 6), .35, .65), (.050, .095, .022), (.115, .165, .045)))
    k.b.inputs["Roughness"].default_value = .95
    k.put(k.b.inputs["Normal"], k.bump(k.noise(oc, 4, 4), .5, .08))
    obj("walk", [(*c, .03) for c in isl(.985)], [tuple(range(128))], C.paint("m_pave", (.46, .42, .37), .85, scale=.1, micro=.05))
    obj("lawn", [(*c, .10) for c in isl(.86)], [tuple(range(128))], k.m)
    src = [tree(s, h) for s, h in ((1, 12), (2, 10), (3, 14), (4, 9))]
    for s in src:
        s.location = (0, 0, -200)
    r = np.random.default_rng(3)
    c = 0
    while c < 74:
        u, f = r.uniform(0, TAU), r.uniform(.62, .95)
        x, y = 128 * math.cos(u) * f, 108 * math.sin(u) * f - 8
        if math.hypot(x / 66, y / 58) < 1 or (y > 20 and x > -70):
            continue
        TR.clone(src[r.integers(4)], (x, y, 0), r.uniform(.75, 1.15), r.uniform(0, 6))
        c += 1
    # 人：站在堡牆上和步道上
    ppl = []
    skn = G.flat("m_lskin", (.36, .20, .13), .6)
    cols = [G.flat(f"m_p{i}", c, .8) for i, c in enumerate(((.26, .06, .05), (.05, .08, .16), (.42, .40, .36), (.05, .05, .06), (.26, .19, .08)))]
    for i in range(110):
        if i < 50:
            x, y, z = r.uniform(-32, 32), r.uniform(30, 36), 6.2
        elif i < 60:
            x, y, z = r.uniform(-7, 7), 8.7, 43.8
        else:
            u = r.uniform(.2, 2.9)
            x, y, z = 121 * math.cos(u), 101 * math.sin(u) - 8, .05
        b = P.person(cols[i % 5], skn, 0, i)
        b.rotation_euler = (0, 0, r.uniform(0, 6))
        b.location = (x, y, z)
        ppl.append(b)
    # 天際線：遠處的曼哈頓，融進霧裡
    k = G.Nodes("m_city")
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    k.put(k.b.inputs["Base Color"], k.mix(k.attr("tone"), (.20, .22, .25), (.46, .42, .37)))
    k.b.inputs["Roughness"].default_value = .45
    wv = k.N.new("ShaderNodeTexWave")
    wv.bands_direction, wv.inputs["Scale"].default_value = "Z", .05
    k.L.new(oc, wv.inputs[0])
    ge = k.N.new("ShaderNodeNewGeometry").outputs["Normal"]
    ps, ns_ = k.N.new("ShaderNodeSeparateXYZ"), k.N.new("ShaderNodeSeparateXYZ")
    k.L.new(oc, ps.inputs[0])
    k.L.new(ge, ns_.inputs[0])
    fz, fu = k.math("DIVIDE", ps.outputs[2], 9.), k.math("DIVIDE", k.math("ADD", ps.outputs[0], ps.outputs[1]), 7.)
    cw = k.N.new("ShaderNodeCombineXYZ")
    k.L.new(k.math("FLOOR", fz), cw.inputs[0])
    k.L.new(k.math("FLOOR", fu), cw.inputs[1])
    k.L.new(k.attr("tone"), cw.inputs[2])
    wn = k.N.new("ShaderNodeTexWhiteNoise")
    k.L.new(cw.outputs[0], wn.inputs["Vector"])
    win = k.math("MULTIPLY", k.math("MULTIPLY", k.math("LESS_THAN", k.math("ABSOLUTE", k.math("SUBTRACT", k.math("FRACT", fz), .5)), .32), k.math("LESS_THAN", k.math("ABSOLUTE", k.math("SUBTRACT", k.math("FRACT", fu), .5)), .34)), k.math("LESS_THAN", k.math("ABSOLUTE", ns_.outputs[2]), .5))
    nv = k.N.new("ShaderNodeValue")
    k.put(k.b.inputs["Emission Color"], k.mix(k.attr("tone"), (1., .62, .26), (1., .84, .58)))
    k.put(k.b.inputs["Emission Strength"], k.math("MULTIPLY", win, k.math("MULTIPLY", k.math("LESS_THAN", wn.outputs["Value"], nv.outputs[0]), 1.9)))
    k.put(k.b.inputs["Base Color"], k.mix(k.math("MULTIPLY", win, .8), k.mix(k.attr("tone"), (.12, .15, .19), (.42, .35, .28)), (.05, .08, .12)))
    P.fogged(k, HZ, .00013)
    cfog = [n for n in k.N if n.type == "EMISSION"][-1]
    B, tn = Boxes(), []
    for i in range(420):
        u = r.uniform(-1, 1)
        x, y = -200 + u * 2600, -2900 - r.uniform(0, 1100)
        hh = r.uniform(25, 90) + 330 * math.exp(-((u + .38) / .22) ** 2) * r.random() ** 1.6 + 190 * math.exp(-((u - .42) / .16) ** 2) * r.random() ** 1.5
        w, t_ = r.uniform(16, 38), r.random()
        q0 = B.n
        B.b(x, y, -2, hh * .8, w, w)
        B.b(x, y, hh * .8, hh, w * .72, w * .72)
        if hh > 230:
            B.b(x, y, hh, hh * 1.22, 2.6, 2.6, .2)
        tn += [t_] * (B.n - q0)
    P.attr(B.make("city", k.m, None), "tone", tn)
    B = Boxes()
    B.b(0, -4600, -3, 10, 9000, 500)
    B.make("shore", k.m, None)
    # 渡輪
    f = P.empty("ferry")
    wh, og, gl = C.paint("m_white", (.75, .75, .72), .45, scale=.5), C.paint("m_orange", (.62, .16, .03), .5, scale=.5), G.flat("m_glass", (.03, .05, .06), .12, coat=.6)
    V = []
    for z, k_ in ((-2.4, .86), (.2, 1.), (1.6, 1.04)):
        V += [(4.6 * k_ * (1 - abs(y) ** 5) * s, y * 21 * (1 + .04 * z), z) for s in (1, -1) for y in np.linspace(-1, 1, 30)[::s]]
    F = [(i * 60 + j, i * 60 + (j + 1) % 60, (i + 1) * 60 + (j + 1) % 60, (i + 1) * 60 + j) for i in range(2) for j in range(60)] + [tuple(range(120, 180))]
    C.finish(P.give(obj("hull", V, F, None, False), og, f), .06)
    B, W, Rl = Boxes(), Boxes(), Boxes()
    for i, (z, l, w) in enumerate(((1.6, 17, 4.1), (4.3, 15.5, 3.9), (7.0, 5, 3.0))):
        B.b(0, (0, 0, 7)[i], z, z + 2.5, w, l)
        B.b(0, (0, 0, 7)[i], z + 2.5, z + 2.7, w + .45, l + .7)
        for j in range(int(l)):
            for s in (-1, 1):
                W.b(s * (w + .01), (0, 0, 7)[i] - l + 1 + j * 2, z + .9, z + 1.9, .05, .72)
    for j in range(40):
        for s in (-1, 1):
            Rl.b(s * 4.2, -15.6 + j * .8, 7.0, 8.0, .03, .03)
    for s in (-1, 1):
        Rl.b(s * 4.2, 0, 8.0, 8.08, .05, 15.7)
    B.b(0, -4, 7, 11.5, .9, 1.1, .85)
    B.bevel("decks", wh, f, .05)
    W.make("fw", gl, f)
    Rl.make("fr", wh, f)
    k = G.Nodes("m_wake")
    kuv = k.attr("wk", "Vector")
    sp = k.N.new("ShaderNodeSeparateXYZ")
    k.L.new(kuv, sp.inputs[0])
    wo = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    wm = k.N.new("ShaderNodeVectorMath")
    k.L.new(wo, wm.inputs[0])
    k.put(k.b.inputs["Base Color"], (.86, .90, .90))
    k.b.inputs["Roughness"].default_value = .6
    ed = k.rng(k.math("ABSOLUTE", sp.outputs[0]), .55, .85)
    ed = k.math("MULTIPLY", k.math("ADD", ed, k.rng(k.math("ABSOLUTE", sp.outputs[0]), .30, .05, 0, .9)), k.rng(k.math("ABSOLUTE", sp.outputs[0]), .90, 1., 1, 0))
    k.put(k.b.inputs["Alpha"], k.math("MULTIPLY", k.math("MULTIPLY", ed, k.rng(k.noise(wm.outputs[0], .55, 6, .65), .40, .62)), k.rng(sp.outputs[1], .0, 1., .95, 0)))
    k.m.surface_render_method = "BLENDED"
    V, U = [], []
    for i in range(60):
        u = i / 59
        for j in range(21):
            v = j / 10 - 1
            V.append((v * (4.6 + 26 * u ** .85), 19 - 210 * u, -2.12 + .5 * math.exp(-((abs(v) - .8) / .12) ** 2) * (1 - u)))
            U.append((v, u, 0))
    w = P.give(obj("wake", V, [(i * 21 + j, i * 21 + j + 1, i * 21 + 22 + j, i * 21 + 21 + j) for i in range(59) for j in range(20)]), k.m, f)
    P.attr(w, "wk", U, "FLOAT_VECTOR")
    # 旗
    mast = P.give(flesh([(0, 0, 0), (0, 0, 24)], [.16, .09], [.16, .09], 12, 1), wh)
    mast.location = (-44, 74, 0)
    k = G.Nodes("m_flag")
    sp = k.N.new("ShaderNodeSeparateXYZ")
    k.L.new(k.attr("fl", "Vector"), sp.inputs[0])
    st = k.math("GREATER_THAN", k.math("FRACT", k.math("MULTIPLY", sp.outputs[1], 6.5)), .5)
    can = k.math("MULTIPLY", k.math("LESS_THAN", sp.outputs[0], .4), k.math("GREATER_THAN", sp.outputs[1], .4615))
    k.put(k.b.inputs["Base Color"], k.mix(can, k.mix(st, (.42, .025, .035), (.80, .78, .74)), (.018, .030, .130)))
    k.b.inputs["Roughness"].default_value = .7
    fu, fv = np.meshgrid(np.linspace(0, 1, 60), np.linspace(0, 1, 26), indexing="ij")
    fl = P.give(obj("flag", np.zeros((60 * 26, 3)), [(i * 26 + j, (i + 1) * 26 + j, (i + 1) * 26 + j + 1, i * 26 + j + 1) for i in range(59) for j in range(25)]), k.m)
    P.attr(fl, "fl", np.stack([fu, fv, 0 * fu], -1), "FLOAT_VECTOR")
    # 入夜的投光燈：雕像四盞、基座兩盞；火炬自己發亮
    bgn = next(n for n in sc.world.node_tree.nodes if n.type == "BACKGROUND")
    spots = []
    for p, tg, en, sz in (((46, 46, 8), (0, 0, 68), 8.0e5, 44), ((-46, 46, 8), (0, 0, 68), 5.5e5, 44), ((30, 60, 7), (0, 0, 34), 8.5e4, 50), ((58, 10, 7), (0, 0, 34), 6.0e4, 50), ((8, 22, 44), (1, 0, 80), 5.0e4, 50)):
        l_ = bpy.data.lights.new("flood", "SPOT")
        l_.color, l_.spot_size, l_.spot_blend, l_.shadow_soft_size = (1., .93, .80), math.radians(sz), .7, 1.5
        o_ = bpy.data.objects.new("flood", l_)
        sc.collection.objects.link(o_)
        o_.location = p
        o_.rotation_euler = (V3(tg) - V3(p)).to_track_quat("-Z", "Y").to_euler()
        spots.append((l_, en))
    fb = next(n for n in a.gold.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    fb.inputs["Emission Color"].default_value = (1., .58, .16, 1)
    # 雲、海鷗
    cl = T.Dust(lambda t: [], n=60, ev=9, col=(1., .97, .93), seed=4)
    rr = np.random.default_rng(21)
    CL = np.stack([rr.uniform(-3200, 3200, 9), rr.uniform(-4300, -2600, 9), rr.uniform(620, 1500, 9)], 1)
    OF, SZ = rr.normal(0, 1, (9, 60, 3)) * (300, 90, 42), rr.uniform(70, 210, (9, 60))
    OF[..., 2] = np.abs(OF[..., 2])
    gull2 = P.Birds(8, lambda i, t: ((17 + 2.2 * i) * math.sin(.42 * t + i * .8 - 1.2), (17 + 2.2 * i) * math.cos(.42 * t + i * .8 - 1.2), 77 + 2.3 * i - 1.6 * t + 1.5 * math.sin(.9 * t + i)), 1.7, seed=4)
    gull = P.Birds(9, lambda i, t: ((62 + 9 * i) * math.cos(.20 * t * (1 + .05 * i) + i * 1.9), (50 + 6 * i) * math.sin(.20 * t * (1 + .05 * i) + i * 1.9) + 40, 24 + 9.5 * i + 3 * math.sin(.5 * t + i)), 1.5)

    mixn = cl.em.inputs[0].links[0].from_node
    ccol = [q for q in mixn.inputs if q.type == "RGBA"]
    CC = [tuple(q.default_value[:3]) for q in ccol]

    def step(t):
        mv.inputs[1].default_value = (1.1 * t, .7 * t, .35 * t)
        f.location, f.rotation_euler = (88 - 7.2 * (t - 6.2), 96 + 7.4 * (t - 6.2), .10 * math.sin(t * 1.1)), (.008 * math.sin(t * .9), .014 * math.sin(t * 1.3), math.radians(44))
        wm.inputs[1].default_value = (0, 10.5 * t, 0)
        x = fu * 7.2
        ph = 2.1 * x - 6.2 * t
        am = .55 * fu ** .7
        fl.location = (-44, 74, 23.4)
        P.setv(fl, np.stack([-x * .97, am * np.sin(ph) + .16 * am * np.sin(2.3 * ph + fv * 3), (fv - 1) * 3.8 - .55 * fu ** 1.5 + .12 * am * np.cos(ph)], -1))
        gull.update(t)
        gull2.update(t)
        nv.outputs[0].default_value = .30 * ss(t, 4.6, 7.4)
        for l_, e_ in spots:
            l_.energy = e_ * ss(t, 5.2, 6.6)
        fb.inputs["Emission Strength"].default_value = 1.5 * ss(t, 5.2, 6.4)
        d = ss((t - 2) / 7.)                                                                       # 太陽往下沉：影子拉長、光變橘
        el, az = math.radians(27 - 30 * d), math.radians(58 + 22 * d)
        sun.rotation_euler = V3((math.cos(el) * math.sin(az), math.cos(el) * math.cos(az), math.sin(el))).to_track_quat("Z", "Y").to_euler()
        sun.data.color = (1., .82 - .40 * d, .60 - .46 * d)
        sun.data.energy = 6.0 * ss(math.degrees(el), -2.5, 12) + .12
        dk = ss(d, .52, 1.)                                                                        # 夕陽 → 暮色
        bgn.inputs[1].default_value = .50 - .16 * dk
        for e, (c0, c1) in zip(cr.elements, ((HZ, (.98, .60, .36)), ((.58, .62, .68), (.72, .56, .50)), ((.22, .43, .74), (.24, .36, .58)), ((.045, .15, .44), (.050, .11, .30)))):
            e.color = (*[u * (1 - d) + v * d for u, v in zip(c0, c1)], 1)
        for e, c1 in zip(cr.elements, ((.62, .30, .20), (.42, .26, .30), (.10, .13, .30), (.014, .030, .105))):
            e.color = (*[u * (1 - dk) + v * dk for u, v in zip(e.color[:3], c1)], 1)
        for q_, c0 in zip(ccol, CC):                                                               # 雲跟著天色染橘再變暗
            q_.default_value = (*[u * (1 - .35 * d * v) * (1 - .88 * dk) for u, v in zip(c0, (.1, .8, 1.3))], 1)
        for q_ in (cfog, sfog):
            q_.inputs[0].default_value = (*[x * (.62 - .22 * dk) for x in cr.elements[0].color[:3]], 1)
        Mx = sc.camera.rotation_euler.to_matrix()
        rx, up = np.array(Mx.col[0]), np.array(Mx.col[1])
        c = (CL[:, None] + OF + np.array([9. * t, 0, 0])).reshape(-1, 3)
        s = SZ.reshape(-1, 1)
        cl.o.data.vertices.foreach_set("co", np.stack([c + s * (rx * i + up * j * .6) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))], 1).astype("f").ravel())
        cl.o.data.attributes["da"].data.foreach_set("value", np.full(len(c) * 4, .15 - .07 * ss(t, 5.0, 7.4), "f"))
        cl.o.data.update()
    return step


def orbit(t):
    """從臉旁邊往後拉、繞開、降到海面高度：近景 → 全景一鏡到底。"""
    q = ss((t - 2) / 5.2)
    a = math.radians(-16 + 62 * q)
    R = 30 + 142 * q ** 1.25
    return (R * math.sin(a), R * math.cos(a), 85 - 66 * q), (1.2 * (1 - q), 0, 83.0 - 34.5 * q), 34 - 3 * q


G.VIEWS["Liberty"] = [((74, 142, 12), (0, 0, 48.5), 29), ((5.5, 26, 77.5), (1.6, 0, 80.2), 46), ((20, 50, 62), (0, 0, 66), 40), ((34, 44, 26), (0, 0, 40), 36)]
G.MVIEW["Liberty"] = orbit

if __name__ == "__main__" and "--" in sys.argv:
    av = sys.argv[sys.argv.index("--") + 1:]
    keep = {}

    def make():
        keep["a"] = Liberty()
        return keep["a"]
    G.SCENE["Liberty"] = lambda: harbor(keep["a"])
    G._demo(av[0], os.path.abspath(av[1]), av[2] if len(av) > 2 else "still", int(av[3]) if len(av) > 3 else 960, make)
