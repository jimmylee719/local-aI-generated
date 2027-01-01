"""Saturn V 升空（長片「能量」第 6 位，SATURN V, FIRST STAGE）。公尺；發射平台甲板 z=0、火箭軸 x=y=0、塔在 −X 側、鏡頭從 −Y 看。
    import craft_saturn as V; a = V.Saturn(); a.update(t)      # t＝影片秒；0 點火、LIFT 離地
試片：blender -b --factory-startup -noaudio -P craft_saturn.py -- Saturn 輸出資料夾 [check|still|motion] [寬]
尺寸：全高 110.6 m、S-IC 42.1 m／直徑 10.06、S-II 24.9、S-IVB 直徑 6.6、F-1 噴口直徑約 3.7（NASA SP-4029、S-IC 與 F-1 條目）。
煙不用流體烘焙（吃記憶體）：每團是凹凸的球，照壽命往外衝、減速、變大、翻滾，受光有體積；離火焰近的那面照成橘色。
結冰：低溫槽外的霜在點火時震落。擺臂先後甩開。"""
import math
import os
import sys
import time

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _craft as C  # noqa: E402
import craft_giants as G  # noqa: E402
import craft_peaks as K  # noqa: E402
import craft_people as P  # noqa: E402
import craft_subs as B  # noqa: E402
from craft_station import block  # noqa: E402

TAU, V3, ss, nss = C.TAU, Vector, G.ss, G.nss
LIFT, Z0 = 2.4, 1.4                                             # 離地的時刻、停在平台上時噴口離甲板
FOG = (.50, .62, .76)
FAIR = float(os.environ.get("SAT_FAIR", "1.6"))                 # 整流罩下緣（從噴口平面算）：拉高就露出更多噴嘴、排氣歧管和箍


def alt(t):
    """離地高度：推重比約 1.2，淨加速度從 1.8 慢慢加到 2.6 m/s²；起步的抖動另外算。"""
    x = max(0., t - LIFT)
    return (.90 * x * x + .016 * x ** 3) * (1 - math.exp(-x / .5))


def power(t):
    """推力：點火 1.2 秒爬滿，之後有細微起伏。"""
    return float(nss(t, 0., 1.2)) * (1 + .05 * math.sin(t * 23) + .04 * math.sin(t * 37 + 1))


# ---------------------------------------------------------------- 工具：很多方樑進一個網格
class Bars:
    def __init__(self):
        self.a, self.b, self.w = [], [], []

    def add(self, a, b, w):
        self.a.append(a); self.b.append(b); self.w.append(w)

    def make(self, name, mat, parent=None):
        a, b, w = np.array(self.a, float), np.array(self.b, float), np.array(self.w, float)[:, None]
        d = C._unit(b - a)
        s = np.cross(d, np.where(np.abs(d[:, 2:]) > .9, [[1., 0, 0]], [[0, 0, 1.]]))
        s = C._unit(s)
        u = np.cross(s, d)
        q = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
        V = np.stack([p + (s * i + u * j) * w / 2 for p in (a, b) for i, j in q], 1).reshape(-1, 3)
        f = np.array([(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (3, 2, 1, 0), (4, 5, 6, 7)])
        o = G.obj(name, V, (np.arange(len(a))[:, None, None] * 8 + f[None]).reshape(-1, 4).tolist(), mat, False)
        o.parent = parent
        return o


def revolve(name, prof, mat, parent, seg=96, rad=None, a0=0., a1=TAU):
    """繞 Z 的回轉面。prof＝[(z, r)]；rad(z, 角度陣列, r) 可改半徑。回傳 (物件, 角度, z)。"""
    prof = np.array(prof, float)
    full = a1 - a0 > TAU - 1e-6
    a = np.linspace(a0, a1, seg, endpoint=not full)
    R = np.stack([np.full(seg, r) if rad is None else rad(z, a, r) for z, r in prof])
    V = np.stack([R * np.cos(a), R * np.sin(a), np.repeat(prof[:, :1], seg, 1)], -1).reshape(-1, 3)
    n = seg if full else seg - 1
    F = [(i * seg + k, i * seg + (k + 1) % seg, (i + 1) * seg + (k + 1) % seg, (i + 1) * seg + k) for i in range(len(prof) - 1) for k in range(n)]
    o = G.obj(name, V, F, mat)
    o.parent = parent
    o.data.set_sharp_from_angle(angle=math.radians(34))
    return o, np.tile(a, len(prof)), np.repeat(prof[:, 0], seg)


# ---------------------------------------------------------------- 材質
def hull_mat():
    """箭身白漆：黑色滾轉標記（屬性 blk）、霜（frost）、焊縫、往下流的髒痕、每塊板的色差。"""
    k = G.Nodes("sv_hull")
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    a, b, s = k.noise(oc, .35, 6, .6), k.noise(oc, 6, 6, .65), k.noise(oc, 1.1, 6, .62, (3., 3., .10))
    white = k.mix(k.rng(a, .3, .7), (.80, .80, .78), (.70, .70, .68))
    white = k.mix(k.math("MULTIPLY", k.rng(s, .50, .74), .42), white, (.36, .34, .31))
    white = k.mix(k.math("MULTIPLY", k.attr("seam"), .55), white, (.28, .28, .28))
    blk = k.mix(k.rng(s, .45, .75), (.020, .021, .023), (.050, .049, .047))
    col = k.mix(k.rng(k.attr("blk"), .45, .55), white, blk)
    fr = k.rng(k.math("ADD", k.attr("frost"), k.math("MULTIPLY", k.math("SUBTRACT", b, .5), 1.1)), .45, .75)
    k.put(k.b.inputs["Base Color"], k.mix(fr, col, (.88, .91, .95)))
    k.put(k.b.inputs["Roughness"], k.math("ADD", k.rng(b, .3, .7, .30, .46), k.math("MULTIPLY", fr, .4)))
    k.b.inputs["Coat Weight"].default_value = .15
    k.put(k.b.inputs["Normal"], k.bump(k.math("MULTIPLY", b, k.math("ADD", .15, fr)), .5, .03, k.bump(a, .25, .05)))
    return k.m


def metal(name, c1, c2, rough=.35, m=1., scale=3.):
    k = G.Nodes(name)
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    a, b = k.noise(oc, scale, 6, .6), k.noise(oc, scale * 9, 5, .65)
    k.put(k.b.inputs["Base Color"], k.mix(k.rng(a, .3, .7), c1, c2))
    k.b.inputs["Metallic"].default_value = m
    k.put(k.b.inputs["Roughness"], k.rng(b, .3, .7, rough - .08, rough + .16))
    k.put(k.b.inputs["Normal"], k.bump(b, .2, .01))
    return k.m


def steel_red(name="sv_red"):
    """塔的橘紅防鏽漆：褪色、鏽痕、往下流的水漬，遠處帶一點霧。"""
    k = G.Nodes(name)
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    a, s = k.noise(oc, .30, 6, .6), k.noise(oc, 1.6, 6, .65, (2., 2., .25))
    c = k.mix(k.rng(a, .3, .7), (.33, .036, .012), (.23, .026, .011))
    k.put(k.b.inputs["Base Color"], k.mix(k.math("MULTIPLY", k.rng(s, .5, .72), .6), c, (.135, .050, .030)))
    k.b.inputs["Roughness"].default_value = .55
    P.fogged(k, FOG, .00010)
    return k.m


# ---------------------------------------------------------------- 火箭
class Rocket:
    """station（公尺，從噴口平面算）→ 外形。"""
    SIC, INT, SII, ADP, S4B, IU, SLA, SM, CM = 42.1, 47.7, 66.9, 73.6, 84.7, 85.6, 94.1, 98.6, 101.9
    R1, R3, R4 = 5.03, 3.30, 1.955
    STR = ((3.6, 10.4), (20.6, 27.4), (39.4, 42.0), (42.2, 47.6), (47.8, 50.2), (64.6, 66.8), (67.0, 73.4), (73.8, 75.6), (83.0, 84.6))      # 有直條桁的區段；其他是光滑的槽壁

    def __init__(self, parent=None):
        g = self.g = P.empty("saturn", parent, (0, 0, Z0))
        self.hull = hull_mat()
        self.dark = metal("sv_dark", (.055, .055, .058), (.10, .098, .095), .5, .7)
        self.bell = metal("sv_bell", (.20, .185, .17), (.115, .105, .10), .38, 1., 1.6)
        self.steel = metal("sv_steel", (.46, .46, .47), (.33, .33, .34), .32)
        self.blanket = metal("sv_blanket", (.46, .45, .43), (.30, .295, .285), .48, .55, 2.5)
        self.red = G.flat("sv_letters", (.52, .018, .020), .45)
        self.navy, self.white = G.flat("sv_navy", (.012, .020, .115), .45), G.flat("sv_w", (.80, .80, .78), .45)
        self.body()
        self.engines()
        self.fins()
        self.details()
        self.capsule()

    def radius(self, z):
        return np.interp(z, [0, self.SII, self.ADP, self.IU, self.SLA], [self.R1, self.R1, self.R3, self.R3, self.R4])

    def black(self, z, a):
        """滾轉標記：每段在四個象限交錯的黑塊。"""
        q = np.floor((a + math.pi / 8) / (math.pi / 4)).astype(int) % 2
        out = np.zeros_like(a)
        for z0, z1, off in ((3.4, 10.5, 0), (20.5, 27.5, 1), (67.0, 73.5, 1), (73.7, 75.7, 1)):
            out = np.where((z > z0) & (z < z1), (q == off) * 1., out)
        out = np.where((z > 46.9) & (z < 47.9), 1., out)
        out = np.where((z > 39.3) & (z < 42.1), (np.floor((a + math.pi / 8) / (math.pi / 4)).astype(int) % 4 == 1) * 1., out)
        out = np.where((z > self.S4B - .02) & (z < self.IU), (q == 1) * 1. * (np.sin(a * 8) > 0), out)
        return out

    def body(self):
        seg = 216 * 4
        zs = [3.5]
        for z in np.r_[np.arange(3.6, self.IU, .55), [v for s in self.STR for v in (s[0] - .03, s[0], s[1], s[1] + .03)], [self.SIC - .05, self.SIC, self.SIC + .05, self.INT - .05, self.INT, self.INT + .05, 46.9, 47.9, self.SII, self.ADP, self.S4B, self.IU]]:
            zs.append(float(z))
        zs = np.unique(np.round(zs, 3))
        ph = np.arange(seg) % 4

        def rad(z, a, r):
            up = any(s[0] <= z <= s[1] for s in self.STR)
            k = .052 * (ph < 2) if up else np.zeros(seg)                           # 桁條是真的凸出來
            hoop = -.020 if any(abs(z - q) < .03 for q in (self.SIC, self.INT)) else 0.
            return r + k + hoop
        o, a, z = revolve("hull", [(v, self.radius(v)) for v in zs], self.hull, self.g, seg, rad)
        P.attr(o, "blk", self.black(z, a % TAU))
        weld = sum(np.exp(-((z - w) / .12) ** 2) for w in (10.5, 14.0, 17.4, 20.5, 27.5, 30.5, 33.5, 36.5, 39.3, 50.3, 53.5, 56.5, 59.5, 62.0, 64.5, 75.7, 78.2, 80.8, 82.9))
        P.attr(o, "seam", np.clip(weld, 0, 1))
        fr = nss(z, 27.2, 29.0) * nss(z, 39.4, 37.5) + nss(z, 50., 52.) * nss(z, 65, 63.) + nss(z, 75.5, 77) * nss(z, 83, 81.5)
        P.attr(o, "frost", np.clip(fr, 0, 1) * .42)
        revolve("hs", [(3.5, 5.0), (3.42, 4.8), (3.45, 0.02)], self.dark, self.g, 64)                    # 底部隔熱板
        for z0, h in ((self.SIC, .16), (self.INT, .14), (self.SII, .16), (self.ADP, .12), (self.S4B, .09), (self.IU, .09), (10.45, .10), (20.55, .10), (27.45, .10), (39.35, .10)):
            r = float(self.radius(z0))                                                                         # 段與段的環框＋螺栓
            revolve("ring", [(z0 - h, r), (z0 - h, r + .075), (z0 + h, r + .075), (z0 + h, r)], self.hull if z0 > 30 else self.steel, self.g, 160)
            C.rivets("bolts", [((r + .072) * np.array([math.cos(q), math.sin(q), 0]) + [0, 0, z0] for q in [0])] and [(((r + .074) * math.cos(q), (r + .074) * math.sin(q), z0), (math.cos(q), math.sin(q), 0)) for q in np.arange(120) * TAU / 120], .035, self.steel, self.g, 6)

    def bent(self, body, size, mat, a, z, turn=0., lift=.05):
        """貼在箭身上的字：先做平的再繞圓柱彎。a＝朝哪個角度。"""
        o = B.text(body, size, mat, self.g, (0, 0, 0), (0, 0, 0), .004)
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bmesh.ops.subdivide_edges(bm, edges=[e for e in bm.edges if e.calc_length() > .5], cuts=4, use_grid_fill=True)
        bm.to_mesh(o.data)
        bm.free()
        V, _ = C.arrays(o)
        c, s = math.cos(turn), math.sin(turn)
        x, y = V[:, 0] * c - V[:, 1] * s, V[:, 0] * s + V[:, 1] * c
        r = self.radius(z + y) + lift + V[:, 2]
        t = a + x / self.radius(z)
        P.setv(o, np.stack([r * np.cos(t), r * np.sin(t), z + y], 1))
        return o

    def engines(self):
        """五具 F-1：管束噴嘴、渦輪排氣歧管（粗細漸變的環）、隔熱毯、噴注器和管線。"""
        self.eng = []
        for i in range(5):
            q = math.pi / 4 + (i - 1) * math.pi / 2
            x, y = (0, 0) if i == 0 else (4.62 * math.cos(q), 4.62 * math.sin(q))
            e = P.empty("f1", self.g, (x, y, 0))
            prof = [(0, 1.83), (.10, 1.86), (.14, 1.83)] + [(z, 1.83 - 1.27 * ss(z, -1.2, 5.2) * 1.0 - .06 * z) for z in np.linspace(.3, 3.6, 22)]
            revolve("bell", prof, self.bell, e, 178 * 2, lambda z, a, r: r + .012 * (np.arange(len(a)) % 2) * (z > 1.35))
            revolve("bell_in", [(.02, 1.78), (1.2, 1.55), (2.4, 1.15), (3.4, .75), (3.5, .02)], self.dark, e, 64)
            for z in (.55, 1.30, 1.9, 2.4, 2.9):
                r = float(np.interp(z, [p[0] for p in prof[3:]], [p[1] for p in prof[3:]]))
                revolve("hoop", [(z - .05, r), (z - .05, r + .07), (z + .05, r + .07), (z + .05, r)], self.steel, e, 72)
            a = np.linspace(0, TAU, 73)
            w = .34 - .15 * np.abs(np.linspace(-1, 1, 73)) ** .8
            r = float(np.interp(1.55, [p[0] for p in prof[3:]], [p[1] for p in prof[3:]]))
            B.tube("manifold", np.stack([(r + .8 * w) * np.cos(a + q), (r + .8 * w) * np.sin(a + q), 1.62 + 0 * a], 1), w, self.blanket, e, 18)
            rg = np.random.default_rng(i)
            nz = lambda z, a_, r_: r_ + .10 * (C.vnoise(np.stack([np.cos(a_) * 2.2, np.sin(a_) * 2.2, 0 * a_ + z * 1.7], 1), 1.6, 3, .55, i) - .5) * 2
            revolve("blanket", [(z, 1.05 + .30 * math.sin((z - 2.7) * 1.6)) for z in np.linspace(2.75, 3.9, 14)], self.blanket, e, 90, nz)
            for k in range(3):
                t = q + 1.9 * k
                B.tube("pipe", B.spline([(1.15 * math.cos(t), 1.15 * math.sin(t), 3.6), (1.35 * math.cos(t + .2), 1.35 * math.sin(t + .2), 2.6), (1.45 * math.cos(t + .5), 1.45 * math.sin(t + .5), 1.75)], 12), .085 + .03 * k, self.steel, e, 10)
            self.eng.append(e)

    def fins(self):
        """四片翼和錐形整流罩，罩住外圈引擎的上半。"""
        for i in range(4):
            q = math.pi / 4 + i * math.pi / 2
            e = P.empty("fin", self.g, (0, 0, 0))
            e.rotation_euler = (0, 0, q)
            st = [(z, 1.95 - 1.80 * ss(z, 2.2, 11.6)) for z in np.linspace(FAIR, 11.2, 26)]                       # 半錐：中心在外圈引擎的軸
            n = 60
            a = np.linspace(-math.pi * .62, math.pi * .62, n)
            V = np.array([(4.62 + .10 - .55 * nss(z, 4, 11) + r * math.cos(t) * 1.02, r * math.sin(t) * 1.06, z) for z, r in st for t in a])
            o = G.obj("fairing", V, [(j * n + k, j * n + k + 1, (j + 1) * n + k + 1, (j + 1) * n + k) for j in range(len(st) - 1) for k in range(n - 1)], self.hull)
            o.parent = e
            zz = V[:, 2]
            P.attr(o, "blk", (np.abs(V[:, 1]) > .02) * (V[:, 1] > 0) * 1.); P.attr(o, "seam", np.exp(-((zz - 5) / .08) ** 2) + np.exp(-((zz - 8) / .08) ** 2)); P.attr(o, "frost", 0 * zz)
            pl = np.array([(6.35, 2.5), (9.55, 2.2), (9.55, 3.5), (6.35, 6.9)])                                    # 翼：梯形、菱形截面
            V, F = [], []
            m, h = 14, 10
            for sd in (-1, 1):
                for u in np.linspace(0, 1, m):
                    for v in np.linspace(0, 1, h):
                        p = (1 - u) * ((1 - v) * pl[0] + v * pl[3]) + u * ((1 - v) * pl[1] + v * pl[2])
                        V.append((p[0], sd * (.02 + .24 * (1 - u * .6) * (1 - abs(2 * v - 1)) ** .8), p[1]))
            for sd in (0, 1):
                F += [tuple((sd * m * h + j * h + k + np.array([0, h, h + 1, 1]))[:: 1 if sd else -1]) for j in range(m - 1) for k in range(h - 1)]
            o = G.obj("fin", V, F, self.hull, False)
            o.parent = e
            P.attr(o, "blk", np.zeros(len(V)) + (i % 2)); P.attr(o, "seam", np.zeros(len(V))); P.attr(o, "frost", np.zeros(len(V)))

    def details(self):
        """系統電纜槽、排氣口、檢修門、天線、旗、字、反推火箭。"""
        rr = lambda z: float(self.radius(z))
        for a, z0, z1, w in ((-1.95, 4, 41.8, .32), (.45, 10.6, 41.8, .26), (-1.15, 48, 66.6, .30), (2.4, 48, 66.6, .26), (-1.95, 74, 84.4, .22), (.45, 27.6, 39.2, .42), (3.4, 27.6, 39.2, .42)):
            c, s = math.cos(a), math.sin(a)
            r = rr((z0 + z1) / 2)
            o = block((0, 0, 0), (.22, w, z1 - z0), [self.white], self.g, .05)
            o.location, o.rotation_euler = ((r + .10) * c, (r + .10) * s, (z0 + z1) / 2), (0, 0, a)
            for z in np.arange(z0 + .6, z1, 1.5):
                o = block((0, 0, 0), (.26, w + .10, .07), [self.steel], self.g, .01)
                o.location, o.rotation_euler = ((r + .10) * c, (r + .10) * s, z), (0, 0, a)
        r_ = np.random.default_rng(4)
        for z, n in ((7.0, 4), (24, 5), (40.6, 6), (45, 8), (49, 5), (65.7, 6), (70, 6), (74.7, 5), (83.8, 5), (85.15, 6)):                    # 檢修門、排氣孔
            for a in r_.uniform(0, TAU, n):
                r = rr(z) + .06
                w = r_.uniform(.35, .8)
                o = block((0, 0, 0), (.06, w, w * r_.uniform(.7, 1.3)), [(self.white, self.steel, self.dark)[r_.integers(3)]], self.g, .02)
                o.location, o.rotation_euler = (r * math.cos(a), r * math.sin(a), z + r_.uniform(-.8, .8)), (0, 0, a)
        for a in np.arange(8) * TAU / 8 + .2:                                                                      # 級間的沉底火箭（ullage）
            e = P.empty("ull", self.g, ((rr(45) + .22) * math.cos(a), (rr(45) + .22) * math.sin(a), 44.6))
            e.rotation_euler = (0, 0, a)
            B.tube("ullage", [(0, 0, -1.5), (0, 0, -1.4), (0, 0, 1.1), (0, 0, 1.8)], [.12, .22, .22, .03], self.white, e, 16)
        front = -math.pi / 2 - .12
        for j, ch in enumerate("USA"):
            self.bent(ch, 3.1, self.red, front, 36.4 - j * 3.15)
        for j, ch in enumerate("UNITED"):
            self.bent(ch, 1.65, self.red, front + .02, 62.6 - j * 1.62)
        for j, ch in enumerate("STATES"):
            self.bent(ch, 1.65, self.red, front + .50, 62.6 - j * 1.62)
        for i in range(13):                                                                                         # 旗：13 條紋＋星區，跟著圓柱彎
            self._patch(front + .62, 35.0, 3.6, 2.3, i / 13, (i + 1) / 13, 0, 1, self.red if i % 2 == 0 else self.white, .030)
        self._patch(front + .62, 35.0, 3.6, 2.3, 0, 7 / 13, 0, .42, self.navy, .040)
        V, F = [], []
        for i in range(9):
            for k in range(6 if i % 2 == 0 else 5):
                u, v = (.035 + .070 * k + (.035 if i % 2 else 0)), (.035 + i * .058)
                t0, z = front + .62 + (u - .5) * 3.6 / 5.03, 35.0 + (0.5 - v) * 2.3
                i0 = len(V)
                for m in range(10):
                    q, w = TAU * m / 10 + math.pi / 2, (.075 if m % 2 == 0 else .030)
                    t = t0 + w * math.cos(q) / 5.03
                    V.append((5.082 * math.cos(t), 5.082 * math.sin(t), z + w * math.sin(q)))
                F.append(tuple(range(i0, i0 + 10)))
        G.obj("stars", V, F, self.white, False).parent = self.g

    def _patch(self, a, z, w, h, v0, v1, u0, u1, mat, lift):
        n = 14
        u = np.linspace(u0, u1, n)
        t = a + (u - .5) * w / 5.03
        r = 5.03 + lift
        V = [(r * math.cos(q), r * math.sin(q), z + (.5 - v) * h) for v in (v0, v1) for q in t]
        G.obj("flag", V, [(k, n + k, n + k + 1, k + 1) for k in range(n - 1)], mat).parent = self.g

    def capsule(self):
        g = self.g
        o, a, z = revolve("sla", [(self.IU, self.R3)] + [(v, float(self.radius(v)) + .01) for v in np.linspace(self.IU + .02, self.SLA, 18)] + [(self.SLA + .02, self.R4)], self.hull, g, 128)
        P.attr(o, "blk", 0 * a); P.attr(o, "frost", 0 * a)
        P.attr(o, "seam", np.exp(-((a % (math.pi / 2) - .4) / .02) ** 2) + np.exp(-((z - 88.6) / .10) ** 2))
        silver = metal("sv_sm", (.62, .63, .65), (.50, .51, .53), .30, .9, 1.5)
        o, a, z = revolve("sm", [(self.SLA, 1.955), (self.SLA + .03, 1.93)] + [(v, 1.955) for v in np.linspace(self.SLA + .1, self.SM, 10)], silver, g, 96, lambda z, a, r: r - .03 * (np.abs((a % (TAU / 6)) - .1) < .035))
        for i in range(4):                                                                                          # 姿態控制噴嘴
            t = math.pi / 4 + i * math.pi / 2
            e = P.empty("rcs", g, (1.97 * math.cos(t), 1.97 * math.sin(t), 97.0))
            e.rotation_euler = (0, 0, t)
            block((.06, 0, 0), (.12, .8, .9), [self.white], e, .03)
            for dy, dz in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                B.tube("noz", [(.16, dy * .12, dz * .12), (.20, dy * .40, dz * .40)], [.05, .13], self.dark, e, 14)
        revolve("bpc", [(self.SM, 1.955), (self.SM + .12, 1.96), (self.CM - .3, .52), (self.CM, .36), (self.CM + .05, .02)], self.white, g, 72)
        t_ = Bars()
        for k in range(4):
            q, n = k * math.pi / 2 + .785, (k + 1) * math.pi / 2 + .785
            lo = lambda t, u: ((.62 - .22 * u) * math.cos(t), (.62 - .22 * u) * math.sin(t), self.CM - .75 + 3.75 * u)
            t_.add(lo(q, 0), lo(q, 1), .085)
            for j in range(4):
                t_.add(lo(q, j / 4), lo(n, (j + 1) / 4), .05); t_.add(lo(q, j / 4), lo(n, j / 4), .05)
        t_.make("tower", self.white, g)
        z = self.CM + 3.0
        revolve("les", [(z, .02), (z, .40), (z + .3, .42), (z + .7, .33), (z + 4.2, .33), (z + 4.25, .37), (z + 4.45, .37), (z + 5.0, .22), (z + 5.6, .05), (z + 5.7, .005)], self.white, g, 40)
        for i in range(4):
            q = i * math.pi / 2
            B.tube("canted", [(.33 * math.cos(q), .33 * math.sin(q), z + .55), (.62 * math.cos(q), .62 * math.sin(q), z + .10)], [.10, .19], self.dark, g, 16)


# ---------------------------------------------------------------- 火焰
def fire_mat(name, cols, power_, tail, edge=1.6, stretch=(1, 1, .10), scale=1.1, head=.015, solid=.62):
    """噴流的外皮：往下流的長條雜訊、越靠邊越透明、尾端碎掉。屬性 s 0–1 沿長度、fx 沿長度的公尺。"""
    k = G.Nodes(name)
    s = k.attr("s")
    oc = k.attr("fp", "Vector")
    mv = k.N.new("ShaderNodeVectorMath")
    k.L.new(oc, mv.inputs[0])
    n1, n2 = k.noise(mv.outputs[0], scale, 6, .62, stretch), k.noise(mv.outputs[0], scale * .30, 3, .5, (1, 1, .28))
    heat = k.math("ADD", k.math("SUBTRACT", 1., s), k.math("ADD", k.math("MULTIPLY", k.math("SUBTRACT", n1, .5), 2.6), k.math("MULTIPLY", k.math("SUBTRACT", n2, .5), 1.6)))
    lw = k.N.new("ShaderNodeLayerWeight")
    lw.inputs[0].default_value = .5
    face = k.math("POWER", k.math("SUBTRACT", 1., lw.outputs["Facing"]), edge)
    core = k.math("MULTIPLY", heat, k.math("ADD", .35, k.math("MULTIPLY", face, .9)))
    c = k.mix(k.rng(core, .15, .95), k.mix(k.rng(core, .0, .35), cols[0], cols[1]), cols[2])
    em, tr, mx = k.N.new("ShaderNodeEmission"), k.N.new("ShaderNodeBsdfTransparent"), k.N.new("ShaderNodeMixShader")
    k.put(em.inputs[0], c)
    pw = k.N.new("ShaderNodeValue")
    k.put(em.inputs[1], k.math("MULTIPLY", pw.outputs[0], k.math("MULTIPLY", k.rng(core, .05, 1.05, .16, 1.5), power_)))
    al = k.math("MULTIPLY", k.rng(k.math("ADD", face, k.math("MULTIPLY", k.math("SUBTRACT", n1, .5), 1.3)), .02, solid), k.math("MULTIPLY", k.rng(k.math("ADD", s, k.math("MULTIPLY", k.math("SUBTRACT", n1, .5), 1.1)), tail[1], tail[0]), k.rng(k.math("ADD", s, k.math("MULTIPLY", k.math("SUBTRACT", n1, .5), head)), 0, head)))
    k.L.new(k.math("MULTIPLY", al, k.rng(pw.outputs[0], 0, .25)), mx.inputs[0])
    k.L.new(tr.outputs[0], mx.inputs[1])
    k.L.new(em.outputs[0], mx.inputs[2])
    k.L.new(mx.outputs[0], next(x for x in k.N if x.type == "OUTPUT_MATERIAL").inputs[0])
    k.m.surface_render_method, k.m.use_backface_culling = "BLENDED", True                    # 只畫正面：前後兩層疊起來會出現格子紋
    return k.m, mv.inputs[1], pw.outputs[0]


class Jet:
    """一股噴流：每格重算長度和半徑。at 出口、r(s) 半徑函數、L(t)。"""
    def __init__(self, name, at, r, mat, parent, n=70, seg=64, seed=0):
        self.at, self.r, self.seed = np.array(at, float), r, seed
        self.s, self.a = np.linspace(0, 1, n), np.arange(seg) * TAU / seg
        self.n, self.seg = n, seg
        self.m, self.off, self.pw = mat
        self.o = G.obj(name, np.zeros((n * seg, 3)), [(i * seg + k, i * seg + (k + 1) % seg, (i + 1) * seg + (k + 1) % seg, (i + 1) * seg + k) for i in range(n - 1) for k in range(seg)], self.m)
        self.o.parent, self.o.visible_shadow = parent, False
        P.attr(self.o, "s", np.repeat(self.s, seg))
        self.o.data.attributes.new("fp", "FLOAT_VECTOR", "POINT")

    def update(self, t, L, pw):
        z = self.s * L
        rag = C.vnoise(np.stack([np.cos(self.a)[None] * 1.6 + 0 * z[:, None], np.sin(self.a)[None] * 1.6 + 0 * z[:, None], (z[:, None] * .11 - t * 8.5) + 0 * self.a[None]], -1), 1.6, 3, .6, self.seed) - .5
        r = self.r(z)[:, None] * (1 + 1.0 * rag * np.clip(z[:, None] / 22, 0, 1) + .10 * np.sin(self.a[None] * 3 + z[:, None] * .22 - t * 9 + self.seed) * np.clip(z[:, None] / 18, 0, 1) + .07 * np.sin(self.a[None] * 7 - z[:, None] * .5 + t * 17) * np.clip(z[:, None] / 12, 0, 1))
        x, y = r * np.cos(self.a), r * np.sin(self.a)
        V = np.stack([x + self.at[0], y + self.at[1], np.repeat(-z[:, None], self.seg, 1) + self.at[2]], -1)
        P.setv(self.o, V)
        P.attr(self.o, "fp", np.stack([x, y, np.repeat(-z[:, None], self.seg, 1)], -1).reshape(-1, 3), "FLOAT_VECTOR")
        self.off.default_value = (self.seed * 7.3, 0, 95. * t)
        self.pw.default_value = pw


# ---------------------------------------------------------------- 煙
class Billow:
    """大團的煙：幾千片面向鏡頭的軟片，每片自己當一顆假球算受光（法線用雜訊推歪 → 花椰菜的凹凸），邊緣用雜訊咬碎。
    比真的球軟、比體積煙快、不會一格一格。透明片在同一個網格裡不會自己排序，所以每格照離鏡頭遠近重排；火焰前後各一個網格。
    flow(t) → dict(p 位置(n,3), s 半徑, a 濃度, h 被火照的程度 0–1, d 陰影 0–1)。"""
    def __init__(self, n, sun, seed=5, col=((.155, .185, .245), (1.02, .97, .90)), fire=((.90, .13, .012), (1., .50, .13)), planes=(400., -120.), soot=0.):
        self.n, self.sun = n, C._unit(np.array(sun, float))
        r = np.random.default_rng(seed)
        self.jit = r.uniform(-.4, .4, n)
        self.off, self.rot, self.spin = r.uniform(0, 80, (n, 3)), r.uniform(0, TAU, n), r.uniform(-.25, .25, n)
        k = G.Nodes("billow")
        uv = k.attr("duv", "Vector")
        ad = k.N.new("ShaderNodeVectorMath")
        k.L.new(uv, ad.inputs[0]); k.L.new(k.attr("doff", "Vector"), ad.inputs[1])

        def cn(sc, det):
            q = k.N.new("ShaderNodeTexNoise")
            q.inputs["Scale"].default_value, q.inputs["Detail"].default_value, q.inputs["Roughness"].default_value = sc, det, .58
            k.L.new(ad.outputs[0], q.inputs["Vector"])
            sp = k.N.new("ShaderNodeSeparateColor")
            k.L.new(q.outputs["Color"], sp.inputs[0])
            return [k.math("SUBTRACT", x, .5) for x in sp.outputs[:3]]
        A, F = cn(1.25, 3), cn(3.4, 5)
        xy = k.N.new("ShaderNodeSeparateXYZ")
        k.L.new(k.attr("dn", "Vector"), xy.inputs[0])                                       # 轉過之後在鏡頭座標的 (u, v)
        ln = k.N.new("ShaderNodeVectorMath")
        ln.operation = "LENGTH"
        k.L.new(uv, ln.inputs[0])
        rr = k.math("ADD", ln.outputs["Value"], k.math("ADD", k.math("MULTIPLY", A[2], .95), k.math("MULTIPLY", F[2], .55)))
        al = k.math("MULTIPLY", k.rng(rr, .80, .52), k.attr("da"), True)
        z = k.math("SQRT", k.math("MAXIMUM", k.math("SUBTRACT", 1., k.math("MULTIPLY", rr, rr)), .02))
        L = []
        for i in range(3):
            v = k.N.new("ShaderNodeValue")
            L.append(v)
        nx = k.math("ADD", xy.outputs[0], k.math("ADD", k.math("MULTIPLY", A[0], 2.0), k.math("MULTIPLY", F[0], 1.7)))
        ny = k.math("ADD", xy.outputs[1], k.math("ADD", k.math("MULTIPLY", A[1], 2.0), k.math("MULTIPLY", F[1], 1.7)))
        lam = k.math("ADD", k.math("ADD", k.math("MULTIPLY", nx, L[0].outputs[0]), k.math("MULTIPLY", ny, L[1].outputs[0])), k.math("MULTIPLY", z, L[2].outputs[0]))
        self.L = [v.outputs[0] for v in L]
        lit = k.math("MULTIPLY", k.rng(lam, -.45, .95, .16, 1.), k.math("SUBTRACT", 1., k.math("MULTIPLY", k.attr("dd"), .86)))
        c = k.mix(lit, *col)
        heat = k.math("MULTIPLY", k.attr("dh"), k.math("ADD", 1., k.math("MULTIPLY", F[0], 1.8)), True)
        if soot:                                                                              # 爆炸用：餘溫先把煙燻黑，再從暗紅燒到橘；灰白直接混紅光會變成粉紅棉花
            c = k.mix(k.math("MULTIPLY", k.rng(heat, 0., .22), soot), c, tuple(x * .55 for x in col[0]))
            c = k.mix(k.rng(heat, .14, .62), c, k.mix(k.rng(heat, .34, 1.), *fire))
        else:
            c = k.mix(k.rng(heat, .02, .85), c, k.mix(k.rng(heat, .25, 1.), *fire))
        em, tr, mx = k.N.new("ShaderNodeEmission"), k.N.new("ShaderNodeBsdfTransparent"), k.N.new("ShaderNodeMixShader")
        k.put(em.inputs[0], c)
        gain = k.N.new("ShaderNodeValue")
        gain.outputs[0].default_value, self.gain = 1., gain.outputs[0]                       # 夜景用：整團的亮度跟著閃光走
        k.put(em.inputs[1], k.math("MULTIPLY", k.math("ADD", 1.02, k.math("MULTIPLY", heat, 1.6)), gain.outputs[0]))
        k.L.new(al, mx.inputs[0]); k.L.new(tr.outputs[0], mx.inputs[1]); k.L.new(em.outputs[0], mx.inputs[2])
        k.L.new(mx.outputs[0], next(x for x in k.N if x.type == "OUTPUT_MATERIAL").inputs[0])
        k.m.surface_render_method = "BLENDED"
        i = np.arange(n) * 4
        self.o = []
        for y in planes:
            o = G.obj("billow", np.zeros((n * 4, 3)), np.stack([i, i + 1, i + 2, i + 3], 1).tolist(), k.m, False)
            o.location, o.visible_shadow = (0, y, 0), False
            for nm, kd in (("duv", "FLOAT_VECTOR"), ("doff", "FLOAT_VECTOR"), ("dn", "FLOAT_VECTOR"), ("da", "FLOAT"), ("dh", "FLOAT"), ("dd", "FLOAT")):
                o.data.attributes.new(nm, kd, "POINT")
            self.o.append(o)
        P.attr(self.o[0], "duv", np.tile([[-1, -1, 0], [1, -1, 0], [1, 1, 0], [-1, 1, 0]], (n, 1)), "FLOAT_VECTOR")
        P.attr(self.o[1], "duv", np.tile([[-1, -1, 0], [1, -1, 0], [1, 1, 0], [-1, 1, 0]], (n, 1)), "FLOAT_VECTOR")

    def shade(self, p, s, a, cell=7., steps=7, dens=.55):
        """自陰影：把煙片的濃度撒進粗格，沿太陽方向一格一格累加 → 0 亮、1 暗。3,600 片約 5 毫秒。"""
        lo = p[a > .01].min(0) - cell
        sh = np.minimum(((p[a > .01].max(0) - lo) / cell).astype(int) + 3, 90)
        ix = np.clip(((p - lo) / cell).astype(int), 0, sh - 1)
        D = np.zeros(sh)
        np.add.at(D, tuple(ix.T), a * np.minimum((s / cell) ** 2, 6.))
        for ax in range(3):
            D = (np.roll(D, 1, ax) + 2 * D + np.roll(D, -1, ax)) / 4
        D /= max(1e-6, np.percentile(D[D > .02], 75) if (D > .02).any() else 1.)
        out = np.zeros(len(p))
        for i in range(1, steps + 1):
            q = (p + np.outer(cell * (i * .9 + self.jit), self.sun) - lo) / cell
            j = q.astype(int)
            ok = ((j >= 0) & (j < sh)).all(1)
            j = np.clip(j, 0, sh - 1)
            out += np.where(ok, D[tuple(j.T)], 0)
        return 1 - np.exp(-dens * out)

    def update(self, t, f, split=0.):
        cam = bpy.context.scene.camera
        if not cam:
            return
        M = np.array(cam.rotation_euler.to_matrix())
        rx, up, bk = M[:, 0], M[:, 1], M[:, 2]
        for v, q in zip(self.L, (rx, up, bk)):
            v.default_value = float(q @ self.sun)
        dep = (f["p"] - np.array(cam.location)) @ -bk
        a = f["a"] * nss(dep, .6 * f["s"], 2.2 * f["s"])                                    # 太貼近鏡頭的淡掉
        w = self.rot + self.spin * t
        cw, sw = np.cos(w), np.sin(w)
        Q = np.array([(-1, -1), (1, -1), (1, 1), (-1, 1)], float)
        for j, o in enumerate(self.o):
            hide = (f["p"][:, 1] > split) if j else (f["p"][:, 1] <= split)
            od = np.argsort(-np.where(hide, -1e6, dep))
            x = Q[None, :, 0] * cw[od, None] - Q[None, :, 1] * sw[od, None]
            y = Q[None, :, 0] * sw[od, None] + Q[None, :, 1] * cw[od, None]
            s = (f["s"] * ~hide)[od, None, None]
            V = f["p"][od, None] + s * (x[..., None] * rx + y[..., None] * up)
            V[:, :, 1] -= o.location[1]
            P.setv(o, V)
            for nm, v in (("da", a), ("dh", f["h"]), ("dd", f["d"])):
                o.data.attributes[nm].data.foreach_set("value", np.repeat(v[od], 4).astype("f"))
            o.data.attributes["doff"].data.foreach_set("vector", np.repeat(self.off[od] + [0, 0, 0] + np.stack([0 * w, 0 * w, .10 * t + 0 * w], 1)[od], 4, 0).astype("f").ravel())
            o.data.attributes["dn"].data.foreach_set("vector", np.stack([x, y, 0 * x], -1).astype("f").ravel())
            o.data.update()


SUN = (.62, -.62, .56)


class Smoke:
    """四股：0 左右導焰溝出口、1 平台下、2 火箭身後的煙柱、3 平台面往外掃的薄霧。"""
    N = (2300, 420, 480, 420)

    def __init__(self, seed=5):
        r = np.random.default_rng(seed)
        self.k = np.repeat(np.arange(4), self.N)
        n = len(self.k)
        u = np.concatenate([(np.arange(c) + r.random(c)) / c for c in self.N])
        self.b = np.choose(self.k, [.05 + 12. * u ** 1.12, .1 + 10. * u, 5.2 + 7.5 * u, .5 + 9. * u])
        self.sx, self.v, self.y, self.z = np.where(r.random(n) < .5, 1., -1.), r.uniform(.12, 1., n) ** .8, r.normal(0, 1, n), r.random(n)
        self.s, self.q, self.w = np.clip(r.lognormal(0, .42, n), .4, 2.4), r.uniform(0, TAU, n), r.uniform(-1, 1, n)
        self.c = Billow(n, SUN, seed + 1)

    def flow(self, t, pw):
        age = np.maximum(t - self.b, 0.)
        k, on = self.k, t > self.b
        e = 1 - np.exp(-age / 2.1)
        p, s, a, h, d = np.zeros((len(k), 3)), np.zeros(len(k)), np.zeros(len(k)), np.zeros(len(k)), np.zeros(len(k))
        # 0：貼地高速噴出 → 減速、往上翻、變大。捲動：繞自己的軌跡轉圈
        R = (18 + 150 * self.v) * e + 3.2 * age
        roll = (2.2 + 5.5 * e) * self.s
        ph = self.q + R / 9.
        s0 = self.s * (1.5 + 8.2 * e * (.45 + .55 * self.v) + .75 * age)
        x0 = self.sx * (13 + R) + roll * np.cos(ph) * self.sx + .8 * age
        z0 = -13.6 + s0 * .45 + self.z ** 1.25 * (1.5 + .33 * R) * e + roll * .6 * (np.sin(ph) + 1) * e + .5 * age * self.z
        y0 = 5 + self.y * (3.5 + .17 * R)
        # 1：平台下
        R1 = (8 + 34 * self.v) * e
        s1 = self.s * (1.2 + 2.6 * e + .22 * age)
        x1, y1, z1 = R1 * np.cos(self.q) * 1.35, 3 + R1 * np.sin(self.q) * .8, -13.6 + s1 * .5 + self.z * 2.6 * e
        # 2：煙柱
        zb = np.array([max(2., Z0 + alt(b) - 66.) if q == 2 else 0. for b, q in zip(self.b, k)])
        R2 = (3 + 6 * e) * np.abs(self.y) + 1.4 * age
        s2 = self.s * (3.0 + 4.6 * e + .8 * age)
        x2, y2, z2 = R2 * np.cos(self.q) + .8 * age, R2 * np.sin(self.q), np.maximum(-9., zb - 20 * e + self.z * 8)
        # 3：甲板上的薄霧
        e3 = 1 - np.exp(-age / .45)
        R3 = 5.5 + (9 + 30 * self.v) * e3
        s3 = self.s * (.7 + 2.2 * e3 + .35 * age)
        x3, y3, z3 = R3 * np.cos(self.q), R3 * np.sin(self.q) * .8, .3 + s3 * .42 + self.z * 1.4 * e3
        for i, (X_, Y_, Z_, S_) in enumerate(((x0, y0, z0, s0), (x1, y1, z1, s1), (x2, y2, z2, s2), (x3, y3, z3, s3))):
            m = k == i
            p[m], s[m] = np.stack([X_, Y_, Z_], 1)[m], S_[m]
        life = np.choose(k, [30., 8., 9., 2.6])
        base = np.choose(k, [.95, .85, .80, .15])
        a = base * nss(age, 0, .22) * (1 - nss(age, life * .45, life)) * on
        top = Z0 + alt(t)
        ax = np.hypot(p[:, 0], p[:, 1] * 1.3)
        seg = np.maximum(0, np.maximum(p[:, 2] - (top - 4), max(-12., top - 95) - p[:, 2]))                 # 離噴流那條線多遠
        near = np.exp(-((ax + seg) / (15 + .06 * np.clip(top, 0, 200))) ** 2)
        exit_ = np.exp(-((np.abs(p[:, 0]) - 17) / 15.) ** 2 - ((p[:, 2] + 12) / 7.) ** 2) * np.exp(-max(0., top - 12) / 45)
        h = np.clip(1.05 * near + .85 * exit_, 0, 1) * pw
        on = a > .01
        d = np.zeros(len(k))
        if on.sum() > 20:
            d = self.c.shade(p, s, a) * np.where(k == 3, .35, 1.)
        return dict(p=p, s=s * 1.45, a=a, h=h, d=d)

    def update(self, t, pw):
        self.c.update(t, self.flow(t, pw))


# ---------------------------------------------------------------- 塔、平台
def pad(parent=None):
    """發射平台＋臍帶塔（紅色桁架、18 層）＋九支擺臂。回傳擺臂 [(空物件, 何時甩, 角度)]。"""
    red, grey, conc = steel_red(), metal("pad_grey", (.30, .30, .29), (.21, .21, .205), .6, .2, .4), metal("pad_conc", (.42, .40, .37), (.30, .285, .265), .85, 0., .12)
    steel = metal("pad_steel", (.40, .40, .40), (.28, .28, .28), .45, .6)
    warn = G.flat("pad_yel", (.62, .40, .02), .5)
    # 平台：中間有洞
    for c, s in (((-13.5, 0, -3.8), (15, 41, 7.6)), ((15.5, 0, -3.8), (19, 41, 7.6)), ((0, -13.4, -3.8), (13.2, 14.2, 7.6)), ((0, 13.4, -3.8), (13.2, 14.2, 7.6)), ((-25, 0, -3.8), (10, 41, 7.6))):
        block(c, s, [grey], None, .12)
    T = Bars()
    for x in np.arange(-29, 25.1, 2.7):                                                             # 側面的肋、欄杆
        T.add((x, -20.62, -7.4), (x, -20.62, -.2), .28)
        T.add((x, -20.3, 0), (x, -20.3, 1.15), .07)
    for z in (-1.4, -4.0, -6.6):
        T.add((-30, -20.66, z), (25, -20.66, z), .22)
    for z in (.6, 1.15):
        T.add((-30, -20.3, z), (25, -20.3, z), .06)
    T.make("mlp_ribs", steel)
    L = Bars()
    for x in (-27, -12, 9, 22):
        for y in (-17, 17):
            L.add((x, y, -7.6), (x, y, -14.4), 1.5)
            L.add((x - 2.2, y, -14.3), (x, y, -9), .5); L.add((x + 2.2, y, -14.3), (x, y, -9), .5)
    L.make("mlp_legs", grey)
    black = metal("pad_scorch", (.050, .046, .042), (.105, .095, .085), .7, .3, 1.2)
    for a in range(4):                                                                              # 壓緊臂：底座、斜撐、夾臂、銷、油壓缸、護罩、螺栓、管線
        q = a * math.pi / 2
        e = P.empty("hold", parent, (6.35 * math.cos(q), 6.35 * math.sin(q), 0))
        e.rotation_euler = (0, 0, q)
        block((1.2, 0, .14), (3.4, 2.7, .28), [black], e, .04)
        for sy in (-.62, .62):
            o = G.obj("web", [(x, sy + dy, z) for dy in (-.13, .13) for x, z in ((2.5, .28), (-.1, .28), (-.1, 3.1), (.7, 3.7), (1.2, 3.3))], [(4, 3, 2, 1, 0), (5, 6, 7, 8, 9)] + [(i, (i + 1) % 5, 5 + (i + 1) % 5, 5 + i) for i in range(5)], black, False)
            o.parent = e
            C.finish(o, .03)
        block((-.35, 0, 3.55), (1.9, .85, .50), [steel], e, .08)
        block((-1.15, 0, 3.25), (.35, 1.0, .75), [steel], e, .06)
        B.tube("pin", [(.35, -.95, 3.2), (.35, .95, 3.2)], .17, steel, e, 16)
        B.tube("cyl", [(1.9, 0, .5), (1.2, 0, 1.9)], .22, grey, e, 16); B.tube("rod", [(1.2, 0, 1.9), (.75, 0, 3.0)], .10, steel, e, 12)
        for sy in (-1.05, 1.05):
            B.tube("line", B.spline([(2.6, sy, .3), (2.2, sy, 1.1), (1.1, sy * .85, 2.0), (.6, sy * .8, 3.0)], 14), .055, warn, e, 8)
        C.rivets("hb", [((x, y, .28), (0, 0, 1)) for x in np.linspace(-.3, 2.7, 9) for y in (-1.2, 1.2)], .07, steel, e, 6)
        c_ = P.empty("corner", parent, (6.1 * math.cos(q + math.pi / 4) * 1.18, 6.1 * math.sin(q + math.pi / 4) * 1.18, 0))
        c_.rotation_euler = (0, 0, q + math.pi / 4)
        block((.9, 0, -.135), (3.4, 9.5, .30), [grey], c_, .01)                                     # 洞的四角：八角形的防焰板
        block((-.80, 0, -.5), (.25, 5.6, 1.1), [black], c_, .03)
    D = Bars()
    for i in range(12):                                                                             # 甲板的鋼板縫、格柵、管溝、欄杆
        D.add((-29.8, -20 + 3.6 * i, .012), (24.8, -20 + 3.6 * i, .012), .05); D.add((-29 + 4.6 * i, -20.2, .012), (-29 + 4.6 * i, 20.2, .012), .05)
    for sx, x0, x1 in ((1, 9.5, 24), ):
        for i in range(30):
            D.add((x0 + .5 * i, -9, .05), (x0 + .5 * i, -5.5, .05), .09)
    for y in (-11.5, 11.0, 12.2):
        D.add((-13, y, .28), (24.5, y, .28), .26)
    for x in np.arange(-12, 24, 3.):
        D.add((x, -11.5, .1), (x, -11.5, .5), .34)
    D.make("deck_lines", black)
    r = np.random.default_rng(31)
    for i in range(26):                                                                             # 閥箱、配電箱、艙口
        x, y = r.uniform(9.5, 23.5), r.uniform(-18.5, 18)
        w = r.uniform(.5, 1.7, 3)
        block((x, y, w[2] * .4), (w[0], w[1], w[2] * .8), [(grey, steel, black, warn)[r.integers(4)]], None, .05)
    for x in (-24, -8, 9, 21):                                                                       # 側面：門、燈、樓梯
        block((x, -20.75, -5.9), (1.1, .1, 2.2), [steel], None, .03)
        block((x, -20.9, -4.4), (.5, .2, .16), [warn], None, .03)
    ST = Bars()
    for i in range(24):
        ST.add((11 + .32 * i, -21.5, -7.4 + .31 * i), (11 + .32 * i, -20.6, -7.4 + .31 * i), .09)
    for y in (-21.5, -20.7):
        ST.add((11, y, -7.4), (18.6, y, 0), .16); ST.add((11, y, -6.3), (18.6, y, 1.1), .07)
    ST.make("stairs", warn)
    # 水泥墩、斜坡
    block((0, 0, -19.2), (118, 96, 9.6), [conc], None, .4)
    n = 60
    # 塔
    X0, W, H, N = -20.5, 6.1, 116., 18
    B1, B2, FL = Bars(), Bars(), Bars()
    c = [(X0 - W, -W), (X0 + W, -W), (X0 + W, W), (X0 - W, W)]
    dz = H / N
    for i in range(N + 1):
        z = i * dz
        for k in range(4):
            a, b = c[k], c[(k + 1) % 4]
            if i < N:
                B1.add((*a, z), (*a, z + dz), .72 - .012 * i)
                m = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                B1.add((*a, z), (*m, z + dz), .34); B1.add((*b, z), (*m, z + dz), .34)
            B1.add((*a, z), (*b, z), .46)
            for h_ in (.55, 1.1):
                o_ = lambda p: (X0 + (p[0] - X0) * 1.16, p[1] * 1.16)
                B2.add((*o_(a), z + h_), (*o_(b), z + h_), .055)
            for u in np.linspace(0, 1, 8, endpoint=False):
                p = o_((a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u))
                B2.add((*p, z), (*p, z + 1.1), .05)
        FL.add((X0 - W * 1.17, 0, z), (X0 + W * 1.17, 0, z), .16)
        block((X0, 0, z), (W * 2.34, W * 2.34, .10), [steel], None, .02)
        for u in range(5):                                                                          # 樓層上的機櫃、管線
            r = np.random.default_rng(i * 9 + u)
            s = r.uniform(.6, 1.9, 3)
            block((X0 + r.uniform(-4.5, 4.5), r.uniform(-5, 4), z + s[2] / 2 + .05), tuple(s), [(grey, steel, red)[r.integers(3)]], None, .05)
    B1.make("lut", red); B2.make("lut_rail", red); FL.make("lut_fl", red)
    block((X0 - .5, 1.2, H / 2), (3.4, 3.4, H), [red], None, .1)                                     # 電梯井
    pr = np.random.default_rng(2)
    for i in range(11):
        x, y = X0 + 2.3 + .42 * i, -W + .75 + .12 * (i % 3)
        B.tube("riser", [(x, y, 0), (x, y, H * (.55 + .4 * pr.random()))], .10 + .06 * (i % 3), (steel, grey, warn)[i % 3], None, 10)
    CR = Bars()                                                                                      # 塔頂吊車
    for s in (-.9, .9):
        CR.add((X0, s, H), (X0, s, H + 7), .5)
        CR.add((X0 + 9, s, H + 6), (X0 - 22, s, H + 6), .34); CR.add((X0 + 9, s, H + 7.6), (X0 - 20, s, H + 7.6), .28)
        for i in range(20):
            CR.add((X0 + 9 - 1.5 * i, s, H + (6 if i % 2 else 7.6)), (X0 + 7.5 - 1.5 * i, s, H + (7.6 if i % 2 else 6)), .16)
    CR.make("crane", red)
    B.tube("mast", [(X0, 0, H + 7), (X0, 0, H + 17)], [.16, .05], red, None, 8)
    # 擺臂
    arms = []
    for i, (z, when) in enumerate(((13.5, -6.), (30.5, LIFT - 1.2), (43.8, LIFT - .15), (52., LIFT), (65.8, LIFT + .15), (76.2, LIFT + .30), (84.6, LIFT + .45), (92.5, LIFT + .60), (99.6, -8.))):
        R = float(np.interp(z, [0, 67, 74, 86, 94, 102], [5.03, 5.03, 3.3, 3.3, 1.96, 1.96]))
        e = P.empty("arm", parent, (X0 + W, -W + .6 if i % 2 else W - .6, z + Z0))
        ln = -(X0 + W) - R - .35
        ty = (W - .6) if i % 2 else -(W - .6)
        Q = Bars()
        nb = 7
        tp = lambda u, sy, sz: (ln * u, ty * u + sy * (1.05 - .45 * u), sz * (1.35 - .55 * u))
        for sy in (-1, 1):
            for sz in (-1, 1):
                Q.add(tp(0, sy, sz), tp(1, sy, sz), .24)
        for k in range(nb + 1):
            u = k / nb
            for sy in (-1, 1):
                Q.add(tp(u, sy, -1), tp(u, sy, 1), .13)
                if k < nb:
                    Q.add(tp(u, sy, -1), tp(u + 1 / nb, sy, 1), .11)
            for sz in (-1, 1):
                Q.add(tp(u, -1, sz), tp(u, 1, sz), .13)
                if k < nb:
                    Q.add(tp(u, -1, sz), tp(u + 1 / nb, 1, sz), .10)
        Q.make("arm", red, e)
        for k in range(4):                                                                            # 臍帶軟管
            y = -.55 + .36 * k
            B.tube("hose", B.spline([(ln * .55, ty * .55 + y, -.9), (ln * .8, ty * .8 + y, -1.7 - .2 * k), (ln * .97, ty * .97 + y * .8, -.5)], 14), .10 + .025 * (k % 2), (steel, grey)[k % 2], e, 8)
        block((ln * .985, ty * .985, 0), (.5, 1.5, 1.8), [grey], e, .08)
        arms.append((e, when, (-1 if i % 2 else 1) * math.radians(102)))
    return arms


class Ice:
    """低溫槽外的霜殼：點火一震就一片片掉下來，邊掉邊翻。"""
    def __init__(self, n=2200, seed=9):
        r = np.random.default_rng(seed)
        self.n = n
        z = np.where(r.random(n) < .5, r.uniform(28, 39, n), np.where(r.random(n) < .75, r.uniform(51, 64, n), r.uniform(76, 82, n)))
        self.a, self.z, self.b = r.uniform(0, TAU, n), z, .35 + 4.6 * r.random(n) ** 1.3
        self.s = r.lognormal(-2.75, .60, n)
        big = r.random(n) < .09                                                              # 離地那一下震下一批大片的，全景看得到
        self.s[big], self.b[big] = r.uniform(.18, .42, big.sum()), LIFT + r.uniform(-.25, .6, big.sum())
        self.v, self.w, self.ph = r.uniform(.6, 2.6, n), r.uniform(-7, 7, n), r.uniform(0, TAU, n)
        base = np.array([(-1, -.7, 0), (.9, -.8, .12), (1.1, .6, 0), (-.7, 1., .1)])
        self.c = base[None] * r.uniform(.6, 1.3, (n, 4, 1))
        i = np.arange(n) * 4
        k = G.Nodes("ice")
        k.put(k.b.inputs["Base Color"], (.90, .94, .98)); k.b.inputs["Roughness"].default_value = .35
        k.b.inputs["Emission Color"].default_value, k.b.inputs["Emission Strength"].default_value = (.8, .9, 1, 1), .12
        self.o = G.obj("ice", np.zeros((n * 4, 3)), np.stack([i, i + 1, i + 2, i + 3], 1).tolist(), k.m, False)

    def update(self, t):
        age = np.maximum(0, t - self.b)
        z0 = np.array([Z0 + alt(min(t, b)) for b in self.b]) + self.z
        v0 = np.array([(alt(b + .02) - alt(b)) / .02 for b in self.b])
        R = np.interp(self.z, [0, 67, 74, 86], [5.1, 5.1, 3.4, 3.4]) + self.v * age + .02
        fall = np.where(age > 0, v0 * age - 4.4 * age ** 2 / (1 + .10 * age), 0)
        p = np.stack([R * np.cos(self.a), R * np.sin(self.a), z0 + fall], 1)
        th = self.ph + self.w * age
        c, s = np.cos(th)[:, None], np.sin(th)[:, None]
        q = self.c * self.s[:, None, None]
        x, y, z = q[..., 0], q[..., 1] * c - q[..., 2] * s, q[..., 1] * s + q[..., 2] * c
        ca, sa = np.cos(self.a)[:, None], np.sin(self.a)[:, None]
        V = np.stack([y * ca - x * sa, y * sa + x * ca, z], -1) * ((age > 0) & (p[:, 2] > -14))[:, None, None] + p[:, None]
        P.setv(self.o, V)


class Saturn:
    t0, dt, tstill, near, clip = .6, 1.0, 6.0, .3, 30000

    def __init__(self, parent=None):
        self.r = Rocket(parent)
        self.arms = pad(parent)
        g = self.r.g
        self.jets = []
        for i, e in enumerate(self.r.eng):
            f = lambda z: 1.78 + .055 * z
            m = fire_mat("jet_dark", ((.020, .008, .004), (.13, .034, .008), (.70, .20, .035)), .9, (.45, 1.), 1.3)              # 貼著噴口那一截較暗：低溫的渦輪廢氣裹在外面
            self.jets.append((Jet("jd", (*e.location[:2], .05), f, m, g, 60, 48, i), 9.))
            m = fire_mat("jet_core", ((.90, .11, .008), (1., .27, .030), (1., .74, .34)), 6.5, (.80, 1.15), .8, head=.26, solid=.20)
            self.jets.append((Jet("jc", (*e.location[:2], -1.3), lambda z: 1.25 + .16 * z, m, g, 110, 48, i + 5), 26.))
        m = fire_mat("plume_out", ((.55, .055, .006), (1., .17, .014), (1., .42, .085)), 2.0, (.62, 1.05), 1.0, (1, 1, .16), .42, .14)
        self.jets.append((Jet("po", (0, 0, -7.), lambda z: 5.2 + .085 * z, m, g, 90, 80, 11), 92.))
        m = fire_mat("plume_in", ((1., .20, .018), (1., .40, .075), (1., .78, .40)), 5.2, (.55, 1.0), 1.0, (1, 1, .16), .42, .14, .22)
        self.jets.append((Jet("pi", (0, 0, -8.), lambda z: 4.0 + .040 * z, m, g, 80, 72, 12), 62.))
        import craft_lightning as Z
        m = 40
        an = np.arange(m) * TAU / m
        self.halo = []
        for rad, col, hot, pw_ in ((62., (1., .20, .02), (1., .46, .12), .20), (17., (1., .38, .07), (1., .78, .42), .75)):       # 火焰周圍的光暈
            V = [(0, 0, 0)] + [(math.cos(x) * q, math.sin(x) * q, 0) for q in (.2, .45, .7, 1.) for x in an]
            F = [(0, 1 + i, 1 + (i + 1) % m) for i in range(m)] + [(1 + j * m + i, 1 + j * m + (i + 1) % m, 1 + (j + 1) * m + (i + 1) % m, 1 + (j + 1) * m + i) for j in range(3) for i in range(m)]
            o = G.obj("halo", V, F, Z.add_mat("halo", col, hot, pw_, 4.))
            P.attr(o, "u", [0.] + [q for q in (.2, .45, .7, 1.) for _ in an])
            o.data.attributes.new("i", "FLOAT", "POINT")
            o.visible_shadow = False
            self.halo.append((o, rad))
        self.smoke, self.ice = Smoke(), Ice()
        self.L = []
        for z, en, r_ in ((-10., 1.7e5, 4.), (-34., 1.6e5, 7.)):
            l_ = bpy.data.lights.new("fire", "POINT")
            l_.color, l_.shadow_soft_size, l_.specular_factor = (1., .50, .20), r_, .4
            l_.use_shadow = False
            o = bpy.data.objects.new("fire", l_)
            bpy.context.scene.collection.objects.link(o)
            o.parent, o.location = g, (0, 0, z)
            self.L.append((o, l_, en, z))

    def update(self, t):
        h, p = alt(t), power(t)
        sh = p * math.exp(-max(0, t - LIFT) / 2.5)
        self.r.g.location = (.35 * float(nss(t, LIFT, LIFT + 7)) + .012 * sh * math.sin(t * 61), .012 * sh * math.sin(t * 53 + 1), Z0 + h)      # 離地後微微偏離塔
        self.r.g.rotation_euler = (0, math.radians(.55) * float(nss(t, LIFT + .5, LIFT + 5)), 0)
        room = Z0 + h + 13.5                                                                                                  # 噴流打到導焰溝就停
        for j, L in self.jets:
            j.update(t, max(1., min(L, room + j.at[2])), p * float(nss(t, .0, .5)))
        for o, l_, en, z in self.L:
            l_.energy = en * p
            o.location = (0, 0, max(z, -room + 2))
        cam = bpy.context.scene.camera
        if cam:
            c = V3((0, 0, max(1., Z0 + h - 12)))
            for o, rad in self.halo:
                o.location = c + (cam.location - c).normalized() * (-22 if rad > 30 else 8)                       # 大的放在火箭後面，不然黑漆會被染成咖啡色
                far = min(1., (cam.location - c).length / 190.) ** 1.5
                o.rotation_euler, o.scale = cam.rotation_euler, (rad, rad * 1.25, rad)
                o.data.attributes["i"].data.foreach_set("value", np.full(len(o.data.vertices), p * far * (1. if rad > 30 else float(nss(h, 3, 16))) * float(nss(t, .3, 1.2)), "f"))
                o.data.update()
        for e, when, a in self.arms:
            x = t - when
            u = 0. if x < 0 else 1 - math.exp(-x * 1.5) * (math.cos(x * 2.1) + .7 * math.sin(x * 2.1)) if x < 9 else 1.
            e.rotation_euler = (0, 0, a * (u if when > 0 else 1.))
        self.smoke.update(t, p)
        self.ice.update(t)

    def check(self):
        ts = np.arange(0, 14, 1 / 60)
        h = np.array([alt(t) for t in ts])
        v = np.gradient(h, 1 / 60)
        print("TRIS CHECK 離塔（箭尾過 116 m）%.1f 秒後｜離地 5 秒高 %.0f m｜最大加速度 %.1f m/s²" % (np.interp(116, h, ts) - LIFT, np.interp(LIFT + 5, ts, h), np.gradient(v, 1 / 60).max()),
              "｜三角形", sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in bpy.data.objects if o.type == "MESH" and not o.name.startswith("billow")), "｜煙片", len(self.smoke.k))


def scene():
    sc = bpy.context.scene
    K.sky(((0., (.56, .68, .82)), (.05, (.44, .60, .80)), (.20, (.20, .40, .70)), (.5, (.075, .20, .50)), (1., (.040, .115, .36))), .70)
    K.sunlamp(SUN, (1., .91, .77), 4.5, .012).data.shadow_maximum_resolution = .12
    K.sunlamp((-.5, -.6, .35), (.60, .74, 1.), .35, .4, False)
    # 地：草地、潟湖、大西洋
    k = G.Nodes("cape")
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    a, b, c = k.noise(oc, .0016, 6, .58), k.noise(oc, .03, 7, .65), k.noise(oc, .4, 6, .7)
    xy = k.N.new("ShaderNodeSeparateXYZ")
    k.L.new(oc, xy.inputs[0])
    land = k.rng(k.math("ADD", a, k.math("MULTIPLY", k.math("SUBTRACT", b, .5), .10)), .485, .50)
    near = k.rng(k.math("ADD", k.math("ABSOLUTE", xy.outputs[0]), k.math("ABSOLUTE", xy.outputs[1])), 330, 520, 1, 0)
    sea = k.rng(k.math("ADD", xy.outputs[1], k.math("MULTIPLY", a, 900.)), 1650, 1700, 1, 0)
    land = k.math("MULTIPLY", k.math("MAXIMUM", land, near), sea)
    gr = k.mix(k.rng(b, .35, .62), k.mix(k.rng(c, .3, .7), (.040, .062, .018), (.10, .115, .040)), (.23, .195, .115))
    k.put(k.b.inputs["Base Color"], k.mix(land, (.018, .055, .080), gr))
    k.put(k.b.inputs["Roughness"], k.rng(land, 0, 1, .12, .95))
    k.put(k.b.inputs["Normal"], k.bump(k.math("MULTIPLY", c, land), .8, .6))
    P.fogged(k, FOG, .00011)
    n = 120
    g = np.linspace(-1, 1, n + 1)
    g = np.sign(g) * (np.abs(g) * 300 + np.abs(g) ** 4 * 17000)
    XX, YY = np.meshgrid(g, g, indexing="ij")
    r = np.maximum(np.abs(XX) / 92, np.abs(YY) / 78)
    Z = -26. + 11.4 * nss(r, 1.75, .95)                                                               # 發射台的土坡
    G.obj("cape", np.stack([XX, YY, Z], -1).reshape(-1, 3), [(i * (n + 1) + j, (i + 1) * (n + 1) + j, (i + 1) * (n + 1) + j + 1, i * (n + 1) + j + 1) for i in range(n) for j in range(n)], k.m)
    gm = G.grass(300000, (-50, 150, -345, -150), 3, (.5, 1.7))
    V, _ = C.arrays(gm)
    q = np.maximum(np.abs(V[:, 0]) / 92, np.abs(V[:, 1]) / 78)
    V[:, 2] += -26.05 + 11.4 * nss(q, 1.75, .95)
    P.setv(gm, V)
    bush = next(x for x in gm.data.materials[0].node_tree.nodes if x.type == "BSDF_PRINCIPLED")
    k2 = G.Nodes("cape_grass")
    q = k2.attr("g")
    k2.put(k2.b.inputs["Base Color"], k2.mix(q, (.045, .062, .018), k2.mix(k2.attr("tone"), (.15, .18, .055), (.34, .30, .13))))
    k2.b.inputs["Roughness"].default_value = .7
    gm.data.materials.clear(); gm.data.materials.append(k2.m)
    # 圍籬、探照燈塔、近處的草
    st = metal("fence", (.34, .34, .34), (.22, .22, .22), .5, .5)
    hz = lambda x, y: -26. + 11.4 * float(nss(max(abs(x) / 92, abs(y) / 78), 1.75, .95))
    Q = Bars()
    for i in range(60):
        x = -120 + 5 * i
        Q.add((x, -122, hz(x, -122)), (x, -122, hz(x, -122) + 2.5), .10)
        for z in (.4, 1.1, 1.8, 2.4):
            Q.add((x, -122, hz(x, -122) + z), (x + 5, -122, hz(x + 5, -122) + z), .035)
    for x, y in ((66, 34), (-84, 40), (92, -58)):
        z0 = hz(x, y)
        for i in range(9):
            w0, w1 = 1.9 - .16 * i, 1.9 - .16 * (i + 1)
            c0, c1 = [(x + a_ * w0, y + b_ * w0, z0 + 4.4 * i) for a_, b_ in ((-1, -1), (1, -1), (1, 1), (-1, 1))], [(x + a_ * w1, y + b_ * w1, z0 + 4.4 * (i + 1)) for a_, b_ in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            for m in range(4):
                Q.add(c0[m], c1[m], .16); Q.add(c0[m], c1[(m + 1) % 4], .08); Q.add(c1[m], c1[(m + 1) % 4], .09)
        for m in range(4):
            block((x - 1.2 + .8 * m, y - .6, z0 + 40.4), (.65, .4, .65), [st], None, .06)
    Q.make("site", st)
    g2 = G.grass(150000, (-10, 125, -149, -84), 5, (.35, 1.1))
    V, _ = C.arrays(g2)
    V[:, 2] += -26.05 + 11.4 * nss(np.maximum(np.abs(V[:, 0]) / 92, np.abs(V[:, 1]) / 78), 1.75, .95)
    P.setv(g2, V)
    g2.data.materials.clear(); g2.data.materials.append(k2.m)
    # 高空薄雲
    k = G.Nodes("cirrus")
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    d = k.math("ADD", k.noise(oc, .00035, 8, .62, (1, 2.4, 1)), k.math("MULTIPLY", k.math("SUBTRACT", k.noise(oc, .00012, 3), .5), .9))
    em, tr, mx = k.N.new("ShaderNodeEmission"), k.N.new("ShaderNodeBsdfTransparent"), k.N.new("ShaderNodeMixShader")
    em.inputs[0].default_value, em.inputs[1].default_value = (.93, .95, 1., 1), .95
    dist = k.N.new("ShaderNodeCameraData").outputs["View Distance"]
    k.L.new(k.math("MULTIPLY", k.rng(d, .47, .76, 0, .75), k.rng(dist, 24000, 9000)), mx.inputs[0])
    k.L.new(tr.outputs[0], mx.inputs[1]); k.L.new(em.outputs[0], mx.inputs[2])
    k.L.new(mx.outputs[0], next(x for x in k.N if x.type == "OUTPUT_MATERIAL").inputs[0])
    k.m.surface_render_method = "BLENDED"
    o = G.obj("cirrus", [(-30000, -30000, 0), (30000, -30000, 0), (30000, 30000, 0), (-30000, 30000, 0)], [(0, 1, 2, 3)], k.m, False)
    o.location, o.visible_shadow = (0, 0, 4200), False


def follow(t):
    """點火時看平台，離地前就拉開停住：讓火箭自己在畫面裡往上走；過了塔腰才慢慢跟。推力大時鏡頭跟著抖。"""
    h, u, w = alt(t), ss(t, .7, 3.9), ss(t, 6.8, 11.5)
    k = power(t) * (.10 + .24 * math.exp(-max(0, t - LIFT) / 2.2))
    j = (k * math.sin(t * 41), 0, k * math.sin(t * 47 + 1))
    p = (62 + 24 * u, -205 - 112 * u, -23.2)
    return p, (2 - 3 * u + j[0] * .5, 0, 14 + 38 * u + h * .55 * w + j[2] * .5), 40 - 7 * u


VIEW = [(9.4, follow), (5.3, ((15, -27, 7.5), (.2, 0, 8.6), 27)), (3.3, ((25, -64, 41), (-3.5, 0, 45.5), 38)), (1.6, ((58, -150, -20), (-6, 0, 20), 38))]


def demo(out, mode, w):
    if os.environ.get("SAT_ENG"):                                                                    # 試引擎近景機位："t,px,py,pz,tx,ty,tz,鏡頭"
        e = [float(x) for x in os.environ["SAT_ENG"].split(",")]
        VIEW[1] = (e[0], (tuple(e[1:4]), tuple(e[4:7]), e[7]))
    sc = bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    T = time.time()
    a = Saturn()
    print("TRIS build %.1fs" % (time.time() - T))
    if "check" in mode:
        a.check()
    if not any(m in mode for m in ("still", "motion")):
        return
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera, cam.data.clip_start, cam.data.clip_end = cam, .3, a.clip
    scene()
    print("TRIS scene %.1fs" % (time.time() - T))
    sc.render.engine = "BLENDER_EEVEE"
    ev = sc.eevee
    ev.use_raytracing, ev.shadow_ray_count, ev.shadow_step_count, ev.shadow_pool_size = False, 1, 6, "1024"
    ev.shadow_resolution_scale = .5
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
        a.update(t)
        sc.render.resolution_percentage, ev.taa_render_samples = pc, sa
        sc.view_settings.exposure = -.45 if name == "s1.png" else 0.                                 # 引擎近景壓低曝光，火才是最亮的
        sc.render.filepath = os.path.join(out, name)
        q = time.time()
        bpy.ops.render.render(write_still=True)
        print("TRIS %s %.1fs" % (name, time.time() - q))
    for m in mode.split("+"):
        if m.startswith("still"):
            for i, (t, v) in enumerate(VIEW):
                if len(m) == 5 or str(i) in m[5:]:
                    shot(t, v, f"s{i}.png", 100, 32)
        if m == "motion":
            for i in range(9):
                t = .5 + i * 1.38
                shot(t, follow, f"m{i}.png", 50, 16)


if __name__ == "__main__" and "--" in sys.argv:
    av = sys.argv[sys.argv.index("--") + 1:]
    demo(os.path.abspath(av[1]), av[2] if len(av) > 2 else "still", int(av[3]) if len(av) > 3 else 960)
