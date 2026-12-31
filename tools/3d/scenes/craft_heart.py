"""跳動的心臟（長片「能量」第 2 位，INSIDE YOU）。單位公分，正面朝 −Y，畫面右＝這個人的左邊。
    import craft_heart as H; a = H.Heart(parent=None); a.update(t)
試片：blender -b --factory-startup -noaudio -P craft_heart.py -- Heart 輸出資料夾 [check|still|still02|motion] [寬]
網格由 heart_mesh.py 先算好（距離場 → 一張皮、冠狀血管分枝）。
跳動照真實順序：心房先收（約早 0.15 秒）→ 心室由心尖往心底扭著收（心尖逆時針、心底順時針）、心底被往下拉、心尖幾乎不動 → 主動脈被推撐開、脈波往外傳 → 快速回彈。"""
import math
import os
import subprocess
import sys

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _craft as C  # noqa: E402
import craft_giants as G  # noqa: E402
import craft_people as P_  # noqa: E402
import craft_sea as S  # noqa: E402
from craft_mosquito import quads, tubev, unit  # noqa: E402

TAU = C.TAU
PERIOD = .95                                             # 一分鐘 63 下，休息時的心跳；真實速度，不放慢
AXIS0, APEX = np.array([-.35, .3, 1.1]), np.array([3.75, -1.25, -7.1])      # 心底中心、心尖


def data():
    f = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_cache", "heart.npz")
    if not os.path.exists(f):
        subprocess.run([os.path.expanduser("~/.local/share/video-skills/venv/bin/python"), os.path.join(os.path.dirname(f), "..", "heart_mesh.py")], check=True)
    return dict(np.load(f))


def muscle_mat():
    """濕的心肌：暗紅、斜走的纖維、溝裡是黃色脂肪、血管群偏淡、表面一層水亮的膜。"""
    k = S.Nodes("ht_muscle")
    p = k.rest()

    def at(n):
        a = k.N.new("ShaderNodeAttribute")
        a.attribute_name = n
        return a.outputs["Fac"]
    fat, vein, art, fib, atr = (at(n) for n in ("fat", "vein", "art", "fib", "atr"))
    n1, n2 = k.noise(p, .55, 6, .6), k.noise(p, 3.2, 6, .65)
    c = k.mix(k.ramp(n1, .30, .70), (.245, .022, .016), (.115, .010, .010))
    c = k.mix(k.math("MULTIPLY", fib, .62), c, (.42, .085, .060))
    c = k.mix(k.math("MULTIPLY", atr, .75), c, k.mix(k.ramp(n2, .3, .7), (.30, .060, .048), (.17, .026, .024)))
    c = k.mix(k.math("MULTIPLY", art, .95), c, k.mix(k.ramp(n2, .3, .7), (.52, .17, .125), (.36, .085, .066)))
    c = k.mix(k.math("MULTIPLY", vein, .90), c, k.mix(k.ramp(n2, .3, .7), (.155, .060, .100), (.085, .030, .062)))
    fm = k.ramp(k.math("ADD", fat, k.math("MULTIPLY", k.math("SUBTRACT", k.noise(p, 1.9, 7, .68), .5), .85)), .36, .72)
    c = k.mix(fm, c, k.mix(k.ramp(n2, .3, .7), (.64, .37, .110), (.50, .235, .070)))
    c = k.mix(k.math("MULTIPLY", at("shade"), .62), c, (.050, .006, .005))
    k.put(k.b.inputs["Base Color"], c)
    k.put(k.b.inputs["Roughness"], k.math("ADD", k.ramp(n2, .3, .7, .30, .56), k.math("MULTIPLY", fm, .06)))
    b = k.b.inputs
    b["Coat Weight"].default_value, b["Coat Roughness"].default_value = .50, .20
    lw = k.N.new("ShaderNodeLayerWeight")                                                   # 不開次表面（EEVEE 會冒滿藍白點）；改用邊緣一點點自己的紅光
    lw.inputs["Blend"].default_value = .35
    k.put(b["Emission Color"], k.mix(fm, (.42, .018, .010), (.45, .16, .03)))
    k.put(b["Emission Strength"], k.math("ADD", k.math("MULTIPLY", lw.outputs["Facing"], .16), .035))
    nn = k.bump(k.noise(p, 9, 7, .7), .42, .04)
    nn = k.bump(fib, .62, .07, nn)
    cell = k.N.new("ShaderNodeTexVoronoi")                                                  # 脂肪一小顆一小顆
    cell.inputs["Scale"].default_value = 6.5
    k.L.new(p, cell.inputs["Vector"])
    nn = k.bump(k.math("MULTIPLY", k.math("SUBTRACT", 1., cell.outputs["Distance"]), fm), .55, .06, nn)
    k.put(b["Normal"], nn)
    k.L.new(nn, b["Coat Normal"])
    return k.m


def vessel_mat(name, col, deep):
    k = S.Nodes(name)
    p = k.rest()
    k.put(k.b.inputs["Base Color"], k.mix(k.ramp(k.noise(p, 2.4, 5), .3, .7), col, deep))
    b = k.b.inputs
    b["Roughness"].default_value, b["Coat Weight"].default_value, b["Coat Roughness"].default_value = .30, .8, .10
    k.put(b["Normal"], k.bump(k.noise(p, 14, 4), .2, .02))
    return k.m


def tissue(name, col, alpha, em=0.):
    """背景的肺、橫膈：失焦的軟組織，邊緣透光。"""
    k = S.Nodes(name)
    p = k.rest()
    lw = k.N.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = .4
    v = k.N.new("ShaderNodeTexVoronoi")
    v.feature = "DISTANCE_TO_EDGE"
    v.inputs["Scale"].default_value = 1.25
    k.L.new(p, v.inputs["Vector"])
    c = k.mix(k.ramp(k.noise(p, .28, 7, .62), .3, .7), col, tuple(x * .42 for x in col))
    c = k.mix(k.math("MULTIPLY", k.ramp(v.outputs["Distance"], .0, .16, 1., 0.), .22), c, tuple(x * .18 for x in col))
    k.put(k.b.inputs["Base Color"], c)
    k.b.inputs["Roughness"].default_value, k.b.inputs["Specular IOR Level"].default_value = .8, .12
    k.put(k.b.inputs["Emission Color"], (.40, .16, .17))
    k.put(k.b.inputs["Emission Strength"], k.math("MULTIPLY", k.math("POWER", lw.outputs["Facing"], 2.5), em))
    k.put(k.b.inputs["Normal"], k.bump(k.noise(p, 1.6, 6), .5, .3))
    return k.m


def sig(x):
    return 1 / (1 + np.exp(-np.clip(x, -40, 40)))


class Heart:
    near, clip, speed = .5, 400, 0
    tstill, t0, dt = 2 * PERIOD + .02, 2 * PERIOD, PERIOD / 9

    def __init__(self, parent=None):
        self.root = r = P_.empty("heart", parent)
        d = data()
        V, W, N = d["V"].astype(float), d["W"].astype(float), d["N"].astype(float)
        L = np.linalg.norm(APEX - AXIS0)
        ax = (APEX - AXIS0) / L
        s = (V - AXIS0) @ ax / L
        rad = V - AXIS0 - s[:, None] * L * ax
        e1 = unit(np.cross(ax, [0, 0, 1.])[None])[0]
        e2 = np.cross(ax, e1)
        th = np.arctan2(rad @ e2, rad @ e1)
        vent = W[:, 0]
        # 表面起伏：斜走的肌束、心耳的皺邊
        fb = C.vnoise(np.stack([np.cos(th) * 1.2, np.sin(th) * 1.2, s * 3], -1), 2., 3, seed=2)
        ph = th * 15 + s * 26 + 3.2 * fb
        fib = (.5 + .5 * np.sin(ph)) * (.35 + .65 * C.vnoise(V, .9, 3, seed=5)) * vent
        ear = W[:, 1] * np.clip(S.smooth(-V[:, 1], -.2, 1.2), 0, 1)
        fr = np.sin(V[:, 0] * 7.5 + 2 * np.sin(V[:, 2] * 2.6)) * np.sin(V[:, 2] * 6.0 + 1) * ear
        G_ = d["G"].astype(float)
        av = np.exp(-(np.abs(G_[:, 0] - G_[:, 1]) / .62) ** 2) * S.smooth(1.9 - np.minimum(G_[:, 0], G_[:, 1]), .6, 1.5)
        iv = np.exp(-(d["sept"].astype(float) / .75) ** 2) * vent * S.smooth(V[:, 1], .8, -.6) * S.smooth(s, 1.02, .3)
        root = np.exp(-((G_[:, 2:4].min(1) - G_[:, 0]) / .5) ** 2) * S.smooth(1.4 - G_[:, 0], .3, 1.2) * .7
        fat = np.clip(1.05 * av + .80 * iv + root + .18 * S.smooth(s, .55, .95) * vent, 0, 1)
        from mathutils.kdtree import KDTree
        big = np.flatnonzero(d["vr"] > .055)                                                  # 大條的血管兩旁有脂肪、底下有接觸的暗邊
        kb = KDTree(len(big))
        for j, i in enumerate(big):
            kb.insert(d["vp"][i], j)
        kb.balance()
        hit = np.array([kb.find(v)[1:] for v in V])
        dv, rv = hit[:, 1], d["vr"][big][hit[:, 0].astype(int)]
        fat = np.clip(fat + .62 * np.exp(-((dv - rv) / (2.2 * rv)) ** 2) * S.smooth(rv, .06, .13) * vent, 0, 1)
        shade = np.exp(-((dv - rv) / .055) ** 2)
        lump = C.vnoise(V, 1.7, 4, seed=8)
        V = V + N * (.030 * (fib - .3) * vent + .075 * fr + fat * (.17 * lump + .02) + .035 * (C.vnoise(V, .8, 3, seed=1) - .5))[:, None]
        self.rest, self.T = V, d["T"]
        me = self.ht = S.mesh("heart", V, [tuple(q) for q in d["T"].tolist()], muscle_mat(), r)
        for n, v in dict(fat=fat, vein=W[:, 4] + .80 * W[:, 3], art=W[:, 2] + .15 * W[:, 3], fib=fib, atr=W[:, 1], shade=shade).items():
            P_.attr(me, n, np.clip(v, 0, 1))
        self.kw = self._weights(V, W)
        # 冠狀血管：每條管子的點跟著最近的皮走（用同一個變形函數，權重取最近的皮點）
        M = [vessel_mat("ht_art", (.50, .035, .022), (.30, .015, .012)), vessel_mat("ht_vein", (.085, .035, .085), (.045, .018, .050))]
        out = {0: ([], [], 0), 1: ([], [], 0)}
        sinks = {0: [], 1: []}
        i = 0
        for n, k in zip(d["vn"], d["vk"]):
            P, R = d["vp"][i:i + n].astype(float), d["vr"][i:i + n].astype(float)
            i += n
            u = np.linspace(0, 1, n)
            R = R * (.18 + .82 * S.smooth(u, 0, .14)) if k or n == 46 else R                               # 靜脈是一路匯進來的，起點要尖
            vs, fs, o = out[int(k)]
            sinks[int(k)].append(np.repeat(.34 * (1 - S.smooth(u, .02, .16)) if n == 46 else 0 * u, 10))     # 主幹的起點沉進脂肪裡
            vs.append(tubev(P, R, 10).reshape(-1, 3))
            fs += quads(n, 10, o)
            out[int(k)] = (vs, fs, o + n * 10)
        self.ves = []
        kd = KDTree(len(V))
        for j, v in enumerate(V):
            kd.insert(v, j)
        kd.balance()
        for k, (vs, fs, _) in out.items():
            v = np.concatenate(vs)
            near = np.array([kd.find(p)[1] for p in v])
            v = v + (V[near] - d["V"][near].astype(float)) * .80 - N[near] * np.concatenate(sinks[k])[:, None]      # 跟著脂肪一起墊高，露出一半
            self.ves.append((S.mesh("coronary", v, fs, M[k], r), v, self._weights(v, W[near])))
        self._around(r)

    def _weights(self, V, W):
        L = np.linalg.norm(APEX - AXIS0)
        ax = (APEX - AXIS0) / L
        s = (V - AXIS0) @ ax / L
        return dict(s=s, vent=W[:, 0], atr=W[:, 1], art=W[:, 2], pul=W[:, 3], ax=ax, L=L)

    @staticmethod
    def waves(t):
        """一個心跳：atr 心房收縮、ven 心室收縮、rec 回彈的過頭。全部是平滑曲線、頭尾接得起來。"""
        p = t / PERIOD
        a = v = 0.
        for k in range(-2, 3):
            x = (p % 1) - k
            a += sig((x - .025) / .018) * (1 - sig((x - .150) / .026))
            v += sig((x - .235) / .022) * (1 - sig((x - .520) / .034)) - .10 * math.exp(-((x - .64) / .055) ** 2)
        return a, v

    def deform(self, V, K, t):
        a, _ = self.waves(t)
        s = K["s"]
        S_ = np.linspace(-.6, 1.3, 40)
        v = np.interp(s, S_, [self.waves(t + .035 * (q - .5))[1] for q in S_])               # 心尖比心底早一點點收
        w = K["vent"]
        ax, L = K["ax"], K["L"]
        C0 = AXIS0 + s[:, None] * L * ax
        R = V - C0
        c = 1 - .235 * v * w * (1 - .25 * np.clip(s, 0, 1))
        tw = v * w * (.50 * (np.clip(s, 0, 1.1) - .35))                                     # 扭轉：心尖約 +9 度、心底約 −5 度
        co, si = np.cos(tw)[:, None], np.sin(tw)[:, None]
        R = R * c[:, None]
        R = R * co + np.cross(ax, R) * si + ax * (R @ ax)[:, None] * (1 - co)
        base = v * .92 * np.clip(1 - s, 0, 1.0) * (w + (1 - w) * np.exp(-np.clip(V[:, 2] - .8, 0, 9) / 2.6))     # 心底被往心尖拉，大血管跟著、越遠越少
        P = C0 + R + ax * base[:, None]
        q = K["atr"] * a
        for cen in ((-3.3, .2, .8), (.8, 2.6, 1.0), (3.2, .1, 1.5), (-2.4, -1.7, 1.7)):
            f = np.exp(-(np.linalg.norm(V - cen, axis=1) / 1.9) ** 2)
            P -= (V - np.array(cen)) * (.42 * q * f)[:, None]
        fill = K["atr"] * v * .045                                                           # 心室收的時候心房被灌滿
        P += (V - np.array([-.5, 1.2, 1.0])) * fill[:, None] * .5
        return P

    def pulse(self, V, N, K, t):
        """脈波：血被推進主動脈，管壁鼓一下，沿血管往外傳。"""
        d = np.linalg.norm(V - np.array([-.3, 0, 1.]), axis=1)
        b = np.interp(d, np.linspace(0, 18, 60), [max(0., self.waves(t - .05 - x * .006)[1]) for x in np.linspace(0, 18, 60)])
        return N * (.17 * b * (K["art"] + .8 * K["pul"]))[:, None]

    def _around(self, r):
        """胸腔：兩側的肺、下面的橫膈，全部退到失焦。"""
        lung, dia = tissue("lung", (.105, .062, .070), 1., .05), tissue("dia", (.30, .075, .055), 1., .10)
        self.lungs = []
        U, A = np.meshgrid(np.linspace(.01, math.pi - .01, 90), np.linspace(0, TAU, 140, endpoint=False), indexing="ij")
        for s in (-1, 1):
            D = np.stack([np.sin(U) * np.cos(A), np.sin(U) * np.sin(A), np.cos(U)], -1)
            z = D[..., 2]
            X = D * np.array([5.9, 7.0, 13.5]) * (1 - .24 * z - .06 * z ** 2)[..., None]
            X[..., 0] *= 1 - .42 * np.clip(-D[..., 1], 0, 1) ** 2 * (np.sign(X[..., 0]) == s)          # 前面收薄成一道緣
            X[..., 0] += s * (10.7 - .6 * z)
            X[..., 1] += 6.8
            X[..., 2] += .5
            crack = np.exp(-(((X[..., 2] + 3.5) * .8 + (X[..., 1] - 6) * .55 + .35 * np.sin(X[..., 0] * .5)) / .20) ** 2)     # 肺葉裂
            X -= D * (.55 * crack)[..., None]
            X = X.reshape(-1, 3)
            self.lungs.append((S.mesh("lung", X, quads(90, 140), lung, r), X, s))
        g = np.linspace(-1, 1, 90)
        X, Y = np.meshgrid(g * 26, g * 18 + 6, indexing="ij")
        Z = -9.3 - .010 * (np.abs(X) - 8) ** 2 - .018 * (Y - 4) ** 2 + .25 * np.sin(X * .7) * np.sin(Y * .5)
        X = np.stack([X, Y, Z], -1).reshape(-1, 3)
        self.dia = (S.mesh("diaphragm", X, [(i * 90 + j, (i + 1) * 90 + j, (i + 1) * 90 + j + 1, i * 90 + j + 1) for i in range(89) for j in range(89)], dia, r), X)

    def update(self, t):
        me = self.ht.data
        if not hasattr(self, "N"):
            self.N = C.arrays(self.ht)[1]
        P = self.deform(self.rest, self.kw, t) + self.pulse(self.rest, self.N, self.kw, t)
        P_.setv(self.ht, P)
        for o, v, K in self.ves:
            P_.setv(o, self.deform(v, K, t))
        _, v = self.waves(t)
        a_, _ = self.waves(t)
        self.root.rotation_euler = (.035 * v, .050 * v - .012 * a_, -.085 * v + .02 * a_)                                  # 整顆收縮時往前頂、微微轉
        br = .5 - .5 * math.cos(TAU * t / 4.6)
        for o, X, s in self.lungs:
            c = np.array([s * 10.7, 6.8, .5])
            P_.setv(o, c + (X - c) * (1 + .030 * br) - np.array([s * .25 * v, 0, 0]) * np.exp(-((X[:, 2] + 2) / 5) ** 2)[:, None])
        o, X = self.dia
        P_.setv(o, X - [0, 0, .8 * br])

    def check(self):
        R = []
        for hz in (240, 480):
            X = np.array([self.deform(self.rest[::60], {k: (v[::60] if isinstance(v, np.ndarray) and len(v) == len(self.rest) else v) for k, v in self.kw.items()}, 2 + i / hz) for i in range(hz)])
            assert np.isfinite(X).all()
            R.append(np.abs(np.diff(X, 2, axis=0)).max() * hz * hz)
        per = np.abs(np.subtract(self.waves(1.), self.waves(1. + PERIOD))).max()
        print(f"TRIS check 折點倍數 {R[1] / R[0]:.2f}、週期接縫 {per:.1e}")


def scene():
    sc = bpy.context.scene
    w = bpy.data.worlds.new("w")
    sc.world = w
    w.use_nodes = True
    next(n for n in w.node_tree.nodes if n.type == "BACKGROUND").inputs["Color"].default_value = (.012, .0050, .0080, 1)
    a = S.area((-13, -21, 15), (0, 0, 0), 9, 5200, (1., .90, .80), "DISK")                   # 主光：左上軟光
    S.area((17, -7, 7), (0, 0, -1), 6, 2100, (1., .42, .30), "DISK")                          # 右側紅色透光
    S.area((-11, 9, 13), (0, 0, 2), 5, 5200, (.62, .78, 1.), "DISK")                          # 後上方輪廓光
    S.area((4, -18, -13), (0, 0, -2), 9, 700, (.55, .62, 1.), "DISK")                        # 下方一點冷光，分出體積
    S.area((0, 16, 3), (0, 5, 0), 10, 500, (1., .20, .14), "DISK")
    rng = np.random.default_rng(6)
    n = 170                                                                                  # 漂過去的紅血球大小的亮點（失焦）
    D = np.stack([rng.uniform(-15, 15, n), rng.uniform(-13, 3, n), rng.uniform(-10, 10, n)], -1)
    D = D[(np.hypot(D[:, 0], D[:, 2]) > 6.0) | (D[:, 1] < -8.5)]
    m = S.simple("mote", (.8, .16, .08), .4)
    b = next(x for x in m.node_tree.nodes if x.type == "BSDF_PRINCIPLED")
    b.inputs["Emission Color"].default_value, b.inputs["Emission Strength"].default_value = (1., .24, .12, 1), .9
    ico = np.array([[0, 0, 1.], [0, 0, -1.], [1., 0, 0], [-1., 0, 0], [0, 1., 0], [0, -1., 0]])
    rr = rng.uniform(.018, .050, len(D))
    mf = [(0, 2, 4), (0, 4, 3), (0, 3, 5), (0, 5, 2), (1, 4, 2), (1, 3, 4), (1, 5, 3), (1, 2, 5)]
    mo = S.mesh("motes", (D[:, None] + ico[None] * rr[:, None, None]).reshape(-1, 3), [tuple(i * 6 + k for k in f) for i in range(len(D)) for f in mf], m)
    e0 = a.data.energy

    def step(t):
        cam = sc.camera
        d = cam.data.dof
        f = cam.rotation_euler.to_matrix() @ Vector((0, 0, -1))
        d.use_dof, d.aperture_fstop = True, float(np.interp(cam.get("lens0", cam.data.lens), (80, 95), (.075, .4)))
        d.focus_distance = (Vector((.6, -2.6, -1.0)) - cam.location).dot(f)
        _, v = Heart.waves(t)
        a.data.energy = e0 * (1 + .07 * v)
        X = D + np.stack([.5 * np.sin(.6 * t + D[:, 2]), .4 * np.sin(.5 * t + D[:, 0]), .4 * t % 1 * 0 + .5 * np.cos(.5 * t + D[:, 1])], -1)
        P_.setv(mo, X[:, None] + ico[None] * rr[:, None, None])
    return step


G.SCENE["Heart"] = scene
G.VIEWS["Heart"] = [((-8., -50., 3.5), (.4, .3, -.35), 74), ((5.5, -25., -1.5), (1.7, -2., -2.4), 95), ((-16., -26., 11.), (-.6, 0, 2.6), 80), ((21., -36., 1.), (.8, 0, -.6), 70)]
G.MVIEW["Heart"] = G.VIEWS["Heart"][0]

if __name__ == "__main__" and "--" in sys.argv:
    av = sys.argv[sys.argv.index("--") + 1:]
    G._demo("Heart", os.path.abspath(av[1]), av[2] if len(av) > 2 else "still", int(av[3]) if len(av) > 3 else 960, Heart)
